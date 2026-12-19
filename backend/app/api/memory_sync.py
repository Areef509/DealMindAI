from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import (
    AuditLog,
    HindsightMemorySync,
    Interaction,
    InteractionEvidence,
)
from backend.app.schemas.memory_sync import (
    MemorySyncActionResponse,
    MemorySyncResponse,
    MemorySyncRetryResponse,
)
from backend.app.services.hindsight_memory import (
    HindsightBankError,
    HindsightConfigurationError,
    HindsightRetentionError,
    HindsightSubmissionRejected,
    build_opportunity_bank_id,
    build_retention_operation_id,
    build_verified_memory_items,
    ensure_opportunity_bank,
    get_hindsight_client,
    submit_interaction_evidence,
)


logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Hindsight Memory"])

MAX_ATTEMPTS = 3

TERMINAL_STATUSES = {
    "completed",
    "failed",
    "cancelled",
}

RETRYABLE_STATUSES = {
    "failed",
    "cancelled",
}



def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def set_tenant_context(
    db: Session,
    tenant_id: UUID,
) -> None:
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


def add_sync_audit(
    db: Session,
    current_user: CurrentUser,
    action: str,
    interaction_id: UUID,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action=action,
            resource_type="interaction",
            resource_id=str(interaction_id),
            details=details or {},
            created_at=utc_now(),
        )
    )


def get_interaction_and_evidence(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
) -> tuple[Interaction, list[InteractionEvidence]]:
    set_tenant_context(db, current_user.tenant_id)

    interaction = db.execute(
        select(Interaction).where(
            Interaction.id == interaction_id,
            Interaction.tenant_id == current_user.tenant_id,
        )
    ).scalar_one_or_none()

    if interaction is None:
        raise HTTPException(
            status_code=404,
            detail="Interaction not found.",
        )

    evidence_records = (
        db.execute(
            select(InteractionEvidence)
            .where(
                InteractionEvidence.interaction_id == interaction_id,
                InteractionEvidence.tenant_id == current_user.tenant_id,
            )
            .order_by(InteractionEvidence.created_at.asc())
        )
        .scalars()
        .all()
    )

    return interaction, list(evidence_records)


def perform_hindsight_submission(
    bank_id: str,
    interaction_id: UUID,
    transcript: str,
    evidence_records: list[InteractionEvidence],
    occurred_at: datetime,
    operation_id: str,
) -> dict[str, Any]:
    """Submit source-verified evidence through the shared Hindsight service."""

    async def _submit() -> dict[str, Any]:
        client = get_hindsight_client()

        try:
            await ensure_opportunity_bank(
                client,
                bank_id,
            )

            return await submit_interaction_evidence(
                client=client,
                bank_id=bank_id,
                interaction_id=interaction_id,
                transcript=transcript,
                evidence_records=evidence_records,
                interaction_occurred_at=occurred_at,
                operation_id=operation_id,
            )

        finally:
            client.close()

    try:
        return asyncio.run(_submit())

    except (
        HindsightBankError,
        HindsightConfigurationError,
        HindsightSubmissionRejected,
        HindsightRetentionError,
    ):
        raise

    except Exception as exc:
        raise HindsightRetentionError(
            "Hindsight submission outcome is uncertain. "
            "Reconcile the existing operation ID before another submission."
        ) from exc


def action_response(
    sync_record: HindsightMemorySync,
    accepted: bool,
    completed: bool,
    message: str,
) -> MemorySyncActionResponse:
    return MemorySyncActionResponse(
        interaction_id=sync_record.interaction_id,
        operation_id=sync_record.operation_id,
        status=sync_record.status,
        accepted=accepted,
        completed=completed,
        submitted_evidence_count=sync_record.submitted_evidence_count,
        retained_evidence_count=sync_record.retained_evidence_count,
        message=message,
    )


def persist_definite_failure(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
    sync_record_id: UUID,
    operation_id: str,
    reason: str,
    error_message: str,
    audit_action: str = "hindsight.memory_sync.failed",
    attempt_number: int | None = None,
) -> None:
    try:
        set_tenant_context(
            db,
            current_user.tenant_id,
        )

        record = db.execute(
            select(HindsightMemorySync)
            .where(
                HindsightMemorySync.id == sync_record_id,
                HindsightMemorySync.tenant_id == current_user.tenant_id,
                HindsightMemorySync.interaction_id == interaction_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if record is None or record.operation_id != operation_id:
            db.rollback()
            return

        if (
            attempt_number is not None
            and record.attempt_count != attempt_number
        ):
            db.rollback()
            return

        if record.status in TERMINAL_STATUSES:
            db.rollback()
            return

        record.status = "failed"
        record.last_error = error_message
        record.updated_at = utc_now()

        details: dict[str, Any] = {
            "operation_id": operation_id,
            "reason": reason,
        }

        if attempt_number is not None:
            details["attempt"] = attempt_number

        add_sync_audit(
            db,
            current_user,
            audit_action,
            interaction_id,
            details,
        )

        db.commit()

    except Exception:
        db.rollback()

        logger.exception(
            "Failed to persist definite Hindsight failure",
            interaction_id=str(interaction_id),
            operation_id=operation_id,
        )

        raise


def persist_uncertain_outcome(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
    sync_record_id: UUID,
    operation_id: str,
    error_message: str,
    audit_action: str,
    attempt_number: int | None = None,
) -> None:
    try:
        set_tenant_context(
            db,
            current_user.tenant_id,
        )

        record = db.execute(
            select(HindsightMemorySync)
            .where(
                HindsightMemorySync.id == sync_record_id,
                HindsightMemorySync.tenant_id == current_user.tenant_id,
                HindsightMemorySync.interaction_id == interaction_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if record is None or record.operation_id != operation_id:
            db.rollback()
            return

        if (
            attempt_number is not None
            and record.attempt_count != attempt_number
        ):
            db.rollback()
            return

        if record.status in TERMINAL_STATUSES:
            db.rollback()
            return

        record.status = "pending"
        record.last_error = error_message
        record.updated_at = utc_now()

        details: dict[str, Any] = {
            "operation_id": operation_id,
            "outcome": "uncertain",
        }

        if attempt_number is not None:
            details["attempt"] = attempt_number

        add_sync_audit(
            db,
            current_user,
            audit_action,
            interaction_id,
            details,
        )

        db.commit()

    except Exception:
        db.rollback()

        logger.exception(
            "Failed to persist uncertain Hindsight outcome",
            interaction_id=str(interaction_id),
            operation_id=operation_id,
        )

        raise


def get_sync_record(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
) -> HindsightMemorySync | None:
    set_tenant_context(
        db,
        current_user.tenant_id,
    )

    return db.execute(
        select(HindsightMemorySync).where(
            HindsightMemorySync.tenant_id == current_user.tenant_id,
            HindsightMemorySync.interaction_id == interaction_id,
        )
    ).scalar_one_or_none()


def get_sync_record_for_update(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
) -> HindsightMemorySync | None:
    set_tenant_context(
        db,
        current_user.tenant_id,
    )

    return db.execute(
        select(HindsightMemorySync)
        .where(
            HindsightMemorySync.tenant_id == current_user.tenant_id,
            HindsightMemorySync.interaction_id == interaction_id,
        )
        .with_for_update()
    ).scalar_one_or_none()


def to_memory_sync_response(
    record: HindsightMemorySync,
) -> MemorySyncResponse:
    return MemorySyncResponse(
        id=record.id,
        interaction_id=record.interaction_id,
        opportunity_id=record.opportunity_id,
        operation_id=record.operation_id,
        status=record.status,
        attempt_count=record.attempt_count,
        submitted_evidence_count=record.submitted_evidence_count,
        retained_evidence_count=record.retained_evidence_count,
        last_error=record.last_error,
        synced_at=record.synced_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def persist_uncertain_and_raise(
    db: Session,
    current_user: CurrentUser,
    interaction_id: UUID,
    sync_record_id: UUID,
    operation_id: str,
    attempt_number: int,
    audit_action: str,
    log_message: str,
    exc: Exception,
) -> None:
    db.rollback()

    try:
        persist_uncertain_outcome(
            db=db,
            current_user=current_user,
            interaction_id=interaction_id,
            sync_record_id=sync_record_id,
            operation_id=operation_id,
            error_message=(
                "Submission outcome uncertain. Reconcile this exact "
                "operation ID before another submission."
            ),
            audit_action=audit_action,
            attempt_number=attempt_number,
        )

    except Exception:
        logger.exception(
            "Could not persist uncertain Hindsight outcome",
            interaction_id=str(interaction_id),
            operation_id=operation_id,
        )

    logger.exception(
        log_message,
        interaction_id=str(interaction_id),
        operation_id=operation_id,
    )

    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=(
            "Hindsight submission outcome is uncertain. "
            "Reconcile this operation before retrying."
        ),
    ) from exc


@router.post(
    "/interactions/{interaction_id}/memory-sync",
    response_model=MemorySyncActionResponse,
    status_code=status.HTTP_200_OK,
)
def submit_memory_sync(
    interaction_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemorySyncActionResponse:

    interaction, evidence_records = get_interaction_and_evidence(
        db,
        current_user,
        interaction_id,
    )

    if not evidence_records:
        raise HTTPException(
            status_code=409,
            detail="No persisted evidence is available for memory sync.",
        )

    existing = get_sync_record(
        db,
        current_user,
        interaction_id,
    )

    if existing is not None:
        if existing.status == "completed":
            return action_response(
                existing,
                True,
                True,
                "This interaction has already been synchronized.",
            )

        if existing.status in {"pending", "processing"}:
            return action_response(
                existing,
                True,
                False,
                "A memory synchronization operation already exists. "
                "This operation is unresolved. Do not submit it again until its outcome is investigated.",
            )

        raise HTTPException(
            status_code=409,
            detail="A previous synchronization exists. Use the retry endpoint.",
        )

    evidence_items = build_verified_memory_items(
        transcript=interaction.transcript,
        evidence_records=evidence_records,
        interaction_id=interaction.id,
        interaction_occurred_at=interaction.occurred_at,
    )

    if not evidence_items:
        raise HTTPException(
            status_code=409,
            detail="No verified evidence is available for Hindsight retention.",
        )

    bank_id = build_opportunity_bank_id(
        current_user.tenant_id,
        interaction.opportunity_id,
    )

    operation_id = build_retention_operation_id(
        interaction.id,
        1,
    )

    
    sync_record = HindsightMemorySync(
       tenant_id=current_user.tenant_id,
       opportunity_id=interaction.opportunity_id,
       interaction_id=interaction.id,
       bank_id=bank_id,
       operation_id=operation_id,
       status="pending",
       attempt_count=1,
       submitted_evidence_count=len(evidence_items),
       retained_evidence_count=None,
       last_error=None,
       synced_at=None,
       created_at=utc_now(),
       updated_at=utc_now(),
)


    try:
        db.add(sync_record)
        db.flush()

        sync_record_id = sync_record.id

        add_sync_audit(
            db,
            current_user,
            "hindsight.memory_sync.requested",
            interaction_id,
            {
                "operation_id": operation_id,
                "attempt": 1,
                "submitted_evidence_count": len(evidence_items),
            },
        )

        db.commit()

    except IntegrityError:
        db.rollback()

        existing = get_sync_record(
            db,
            current_user,
            interaction_id,
        )

        if existing is not None:
            return action_response(
                existing,
                existing.status in {
                    "pending",
                    "processing",
                    "completed",
                },
                existing.status == "completed",
                "A synchronization operation already exists.",
            )

        raise HTTPException(
            status_code=409,
            detail=(
                "A synchronization operation could not be created "
                "because of a conflict."
            ),
        )

    except Exception:
        db.rollback()
        raise

    try:
        submission_result = perform_hindsight_submission(
            bank_id=bank_id,
            interaction_id=interaction.id,
            transcript=interaction.transcript,
            evidence_records=evidence_records,
            occurred_at=interaction.occurred_at,
            operation_id=operation_id,
        )

        set_tenant_context(
            db,
            current_user.tenant_id,
        )

        current = db.execute(
            select(HindsightMemorySync)
            .where(
                HindsightMemorySync.id == sync_record_id,
                HindsightMemorySync.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        ).scalar_one()

        if (
            current.operation_id != operation_id
            or current.attempt_count != 1
        ):
            db.rollback()

            raise HTTPException(
                status_code=409,
                detail="The operation changed while submission was in progress.",
            )

        if current.status not in TERMINAL_STATUSES:
            current.status = "completed"
            current.submitted_evidence_count = submission_result[
                "submitted_evidence_count"
            ]
            current.retained_evidence_count = submission_result[
                "retained_evidence_count"
            ]
            current.synced_at = utc_now()
            current.last_error = None
            current.updated_at = utc_now()

        add_sync_audit(
            db,
            current_user,
            "hindsight.memory_sync.completed",
            interaction_id,
            {
                "operation_id": operation_id,
                "attempt": 1,
                "submitted_evidence_count": (
                    submission_result["submitted_evidence_count"]
                ),
                "retained_evidence_count": (
                    submission_result["retained_evidence_count"]
                ),
                "provider_async": False,
            },
        )

        db.commit()

        latest = get_sync_record(
            db,
            current_user,
            interaction_id,
        )

        if latest is None:
            raise HTTPException(
                status_code=404,
                detail="Sync record not found.",
            )

        return action_response(
            latest,
            True,
            latest.status == "completed",
            "Hindsight synchronously retained and confirmed all verified evidence.",
        )

    except HindsightSubmissionRejected as exc:
        db.rollback()

        persist_definite_failure(
            db,
            current_user,
            interaction_id,
            sync_record_id,
            operation_id,
            "provider_rejected_submission",
            "Hindsight definitively rejected the retention request.",
            "hindsight.memory_sync.rejected",
            1,
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "Hindsight rejected the retention request. "
                "The operation was marked failed."
            ),
        ) from exc

    except HindsightConfigurationError as exc:
        db.rollback()

        persist_definite_failure(
            db,
            current_user,
            interaction_id,
            sync_record_id,
            operation_id,
            "local_hindsight_configuration_error",
            "Local Hindsight configuration is invalid.",
            attempt_number=1,
        )

        raise HTTPException(
            status_code=503,
            detail="Hindsight configuration is unavailable.",
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        persist_uncertain_and_raise(
            db,
            current_user,
            interaction_id,
            sync_record_id,
            operation_id,
            1,
            "hindsight.memory_sync.outcome_uncertain",
            "Initial Hindsight memory submission outcome is uncertain",
            exc,
        )


@router.get(
    "/interactions/{interaction_id}/memory-sync",
    response_model=MemorySyncResponse,
)
def get_memory_sync(
    interaction_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemorySyncResponse:

    record = get_sync_record(
        db,
        current_user,
        interaction_id,
    )

    if record is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No memory synchronization record exists "
                "for this interaction."
            ),
        )

    return to_memory_sync_response(record)


@router.post(
    "/interactions/{interaction_id}/memory-sync/reconcile",
    response_model=MemorySyncActionResponse,
)
def reconcile_memory_sync(
    interaction_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemorySyncActionResponse:
    """Do not infer completion for legacy async attempts from missing operations."""
    get_interaction_and_evidence(
        db,
        current_user,
        interaction_id,
    )
    record = get_sync_record(
        db,
        current_user,
        interaction_id,
    )

    if record is None:
        raise HTTPException(
            status_code=404,
            detail=(
                "No memory synchronization record exists "
                "for this interaction."
            ),
        )

    if record.status in TERMINAL_STATUSES:
        return action_response(
            record,
            record.status == "completed",
            record.status == "completed",
            f"The synchronization is already {record.status}.",
        )

    raise HTTPException(
        status_code=409,
        detail=(
            "This record was created by the previous asynchronous workflow. "
            "The current synchronous workflow cannot prove whether that old "
            "submission was retained. Local state was not changed and no "
            "new submission was made. Verify the Hindsight bank manually "
            "before deciding whether a new attempt is safe."
        ),
    )


@router.post(
    "/interactions/{interaction_id}/memory-sync/retry",
    response_model=MemorySyncRetryResponse,
    status_code=status.HTTP_200_OK,
)
def retry_memory_sync(
    interaction_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemorySyncRetryResponse:

    interaction, evidence_records = get_interaction_and_evidence(
        db,
        current_user,
        interaction_id,
    )

    if not evidence_records:
        raise HTTPException(
            status_code=409,
            detail="No persisted evidence is available for memory sync.",
        )

    evidence_items = build_verified_memory_items(
        transcript=interaction.transcript,
        evidence_records=evidence_records,
        interaction_id=interaction.id,
        interaction_occurred_at=interaction.occurred_at,
    )

    if not evidence_items:
        raise HTTPException(
            status_code=409,
            detail="No verified evidence is available for Hindsight retention.",
        )

    record = get_sync_record_for_update(
        db,
        current_user,
        interaction_id,
    )

    if record is None:
        db.rollback()

        raise HTTPException(
            status_code=404,
            detail=(
                "No memory synchronization record exists. "
                "Submit the initial synchronization first."
            ),
        )

    if record.status not in RETRYABLE_STATUSES:
        current_status = record.status
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot retry a synchronization with status "
                f"'{current_status}'. Only failed or cancelled operations "
                f"can be retried."
            ),
        )

    if record.attempt_count >= MAX_ATTEMPTS:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                f"Maximum retry attempts ({MAX_ATTEMPTS}) have been reached."
            ),
        )

    sync_record_id = record.id
    previous_operation_id = record.operation_id
    next_attempt = record.attempt_count + 1

    new_operation_id = build_retention_operation_id(
        interaction.id,
        next_attempt,
    )

    record.operation_id = new_operation_id
    record.attempt_count = next_attempt
    record.status = "pending"
    record.submitted_evidence_count = len(evidence_items)
    record.retained_evidence_count = None
    record.last_error = None
    record.synced_at = None
    record.updated_at = utc_now()

    add_sync_audit(
        db,
        current_user,
        "hindsight.memory_sync.retry_requested",
        interaction_id,
        {
            "previous_operation_id": previous_operation_id,
            "operation_id": new_operation_id,
            "attempt": next_attempt,
            "submitted_evidence_count": len(evidence_items),
        },
    )

    try:
        db.commit()

    except Exception:
        db.rollback()
        raise

    bank_id = build_opportunity_bank_id(
        current_user.tenant_id,
        interaction.opportunity_id,
    )

    try:
        submission_result = perform_hindsight_submission(
            bank_id=bank_id,
            interaction_id=interaction.id,
            transcript=interaction.transcript,
            evidence_records=evidence_records,
            occurred_at=interaction.occurred_at,
            operation_id=new_operation_id,
        )

        set_tenant_context(
            db,
            current_user.tenant_id,
        )

        current = db.execute(
            select(HindsightMemorySync)
            .where(
                HindsightMemorySync.id == sync_record_id,
                HindsightMemorySync.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        ).scalar_one()

        if (
            current.operation_id != new_operation_id
            or current.attempt_count != next_attempt
        ):
            db.rollback()

            raise HTTPException(
                status_code=409,
                detail=(
                    "The retry operation changed while submission "
                    "was in progress."
                ),
            )

        if current.status not in TERMINAL_STATUSES:
            current.status = "completed"
            current.submitted_evidence_count = submission_result[
                "submitted_evidence_count"
            ]
            current.retained_evidence_count = submission_result[
                "retained_evidence_count"
            ]
            current.synced_at = utc_now()
            current.last_error = None
            current.updated_at = utc_now()

        add_sync_audit(
            db,
            current_user,
            "hindsight.memory_sync.retry_completed",
            interaction_id,
            {
                "operation_id": new_operation_id,
                "attempt": next_attempt,
                "submitted_evidence_count": (
                    submission_result["submitted_evidence_count"]
                ),
                "retained_evidence_count": (
                    submission_result["retained_evidence_count"]
                ),
                "provider_async": False,
            },
        )

        db.commit()

        latest = get_sync_record(
            db,
            current_user,
            interaction_id,
        )

        if latest is None:
            raise HTTPException(
                status_code=404,
                detail="Memory sync record not found.",
            )

        return MemorySyncRetryResponse(
            interaction_id=latest.interaction_id,
            operation_id=latest.operation_id,
            status=latest.status,
            accepted=True,
            completed=latest.status == "completed",
            submitted_evidence_count=latest.submitted_evidence_count,
            retained_evidence_count=latest.retained_evidence_count,
            message=(
                "Hindsight synchronously retained and confirmed all "
                "verified evidence."
            ),
            attempt_count=latest.attempt_count,
        )

    except HindsightSubmissionRejected as exc:
        db.rollback()

        try:
            persist_definite_failure(
                db=db,
                current_user=current_user,
                interaction_id=interaction_id,
                sync_record_id=sync_record_id,
                operation_id=new_operation_id,
                reason="provider_rejected_retry",
                error_message=(
                    "Hindsight definitively rejected the retry request."
                ),
                audit_action="hindsight.memory_sync.retry_rejected",
                attempt_number=next_attempt,
            )

        except Exception:
            logger.exception(
                "Could not persist rejected retry"
            )

        raise HTTPException(
            status_code=502,
            detail=(
                "Hindsight rejected the retry request. "
                "The operation was marked failed."
            ),
        ) from exc

    except HindsightConfigurationError as exc:
        db.rollback()

        try:
            persist_definite_failure(
                db=db,
                current_user=current_user,
                interaction_id=interaction_id,
                sync_record_id=sync_record_id,
                operation_id=new_operation_id,
                reason="local_hindsight_configuration_error",
                error_message=(
                    "Local Hindsight configuration is invalid."
                ),
                audit_action="hindsight.memory_sync.retry_failed",
                attempt_number=next_attempt,
            )

        except Exception:
            logger.exception(
                "Could not persist retry configuration failure"
            )

        raise HTTPException(
            status_code=503,
            detail="Hindsight configuration is unavailable.",
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        persist_uncertain_and_raise(
            db,
            current_user,
            interaction_id,
            sync_record_id,
            new_operation_id,
            next_attempt,
            "hindsight.memory_sync.retry_outcome_uncertain",
            "Hindsight retry outcome is uncertain",
            exc,
        )