
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import (
    AuditLog,
    DealOutcome,
    DealOutcomeMemorySync,
)
from backend.app.schemas.outcome_memory_sync import (
    OutcomeMemorySyncActionResponse,
    OutcomeMemorySyncResponse,
)
from backend.app.services.hindsight_memory import (
    HindsightBankError,
    HindsightConfigurationError,
    HindsightRetentionError,
    HindsightSubmissionRejected,
    build_outcome_bank_id,
    ensure_outcome_bank,
    get_hindsight_client,
)


logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/outcomes",
    tags=["Outcome Memory Learning"],
)

MAX_ATTEMPTS = 3


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def set_tenant_context(db: Session, tenant_id: UUID) -> None:
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


def sanitize_reported_reason(reason: str) -> str:
    """Redact common direct contact details from reported rationale."""
    value = reason.strip()

    value = re.sub(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        "[redacted-email]",
        value,
        flags=re.IGNORECASE,
    )

    value = re.sub(
        r"https?://\S+|www\.\S+",
        "[redacted-url]",
        value,
        flags=re.IGNORECASE,
    )

    value = re.sub(
        r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)",
        "[redacted-phone]",
        value,
    )

    return value


def build_outcome_memory_item(outcome: DealOutcome) -> dict:
    """
    Build a provenance-preserving outcome memory.

    Rationale verification and source provenance are read from
    persisted CRM fields. Missing explanations are never invented.
    """

    raw_reason = getattr(outcome, "reason", None)

    rationale_verification = getattr(
        outcome,
        "rationale_verification",
        None,
    )

    if rationale_verification not in {
        "user_reported_unverified",
        "not_provided",
    }:
        raise ValueError(
            "Outcome has an invalid rationale verification classification."
        )

    has_reported_reason = (
        isinstance(raw_reason, str)
        and bool(raw_reason.strip())
    )

    if rationale_verification == "user_reported_unverified":
        if not has_reported_reason:
            raise ValueError(
                "Outcome rationale classification conflicts with its reason."
            )

        reason = sanitize_reported_reason(raw_reason)

        rationale_text = (
            "Rationale provenance: user-reported and not independently verified\n"
            f"Reported rationale: {reason}\n"
        )

        rationale_context = (
            "Any supplied rationale is user-reported and must not be "
            "treated as independently verified causal evidence."
        )

    else:
        if has_reported_reason:
            raise ValueError(
                "Outcome is marked not_provided but contains a rationale."
            )

        rationale_text = (
            "Rationale provenance: not provided\n"
            "No causal explanation was supplied.\n"
        )

        rationale_context = (
            "No rationale was supplied. Do not infer or invent a cause "
            "for this outcome."
        )

    source_type = getattr(outcome, "source_type", None)
    source_dataset = getattr(outcome, "source_dataset", None)
    source_record_id = getattr(outcome, "source_record_id", None)

    if source_type not in {"manual", "historical_import"}:
        raise ValueError("Outcome has an invalid source type.")

    if source_type == "manual":
        if source_dataset is not None or source_record_id is not None:
            raise ValueError(
                "Manual outcome contains unexpected import provenance."
            )

    elif not (
        isinstance(source_dataset, str)
        and source_dataset.strip()
        and isinstance(source_record_id, str)
        and source_record_id.strip()
    ):
        raise ValueError(
            "Historical outcome is missing source dataset provenance."
        )

    provenance_text = f"Record source type: {source_type}\n"

    metadata = {
        "record_type": "deal_outcome",
        "outcome_id": str(outcome.id),
        "outcome": outcome.outcome,
        "origin": outcome.origin,
        "source_type": source_type,
        "rationale_verification": rationale_verification,
        "outcome_at": outcome.outcome_at.isoformat(),
    }

    tags = [
        "deal-intelligence",
        "deal-outcome",
        f"outcome-{outcome.outcome}",
        f"origin-{outcome.origin}",
        f"source-{source_type}",
        f"rationale-{rationale_verification}",
    ]

    if source_type == "historical_import":
        provenance_text += (
            f"Source dataset: {source_dataset}\n"
            f"Source record ID: {source_record_id}\n"
        )

        metadata.update({
            "source_dataset": source_dataset,
            "source_record_id": source_record_id,
        })

        tags.append("historical-import")

    content = (
        "Recorded deal outcome\n"
        f"Outcome classification: {outcome.outcome}\n"
        f"Data origin: {outcome.origin}\n"
        f"{provenance_text}"
        f"{rationale_text}"
        f"Recorded outcome date: {outcome.outcome_at.isoformat()}"
    )

    return {
        "content": content,
        "timestamp": outcome.outcome_at,
        "context": (
            "A tenant-scoped CRM deal outcome. "
            "The classification is a recorded CRM outcome. "
            f"{rationale_context}"
        ),
        "metadata": metadata,
        "tags": tags,
    }


def add_audit(
    db: Session,
    current_user: CurrentUser,
    outcome_id: UUID,
    action: str,
    details: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=current_user.tenant_id,
            actor_user_id=current_user.id,
            action=action,
            resource_type="deal_outcome",
            resource_id=str(outcome_id),
            details=details or {},
            created_at=utc_now(),
        )
    )


def to_response(
    record: DealOutcomeMemorySync,
) -> OutcomeMemorySyncResponse:
    return OutcomeMemorySyncResponse.model_validate(record)


def to_action_response(
    record: DealOutcomeMemorySync,
    message: str,
) -> OutcomeMemorySyncActionResponse:
    return OutcomeMemorySyncActionResponse(
        outcome_id=record.outcome_id,
        operation_id=record.operation_id,
        bank_id=record.bank_id,
        status=record.status,
        accepted=record.status in {"processing", "completed"},
        completed=record.status == "completed",
        submitted_memory_count=record.submitted_memory_count,
        retained_memory_count=record.retained_memory_count,
        attempt_count=record.attempt_count,
        message=message,
    )


async def perform_provider_submission(
    bank_id: str,
    item: dict,
) -> int:
    """Create the outcome bank and confirm synchronous memory retention."""
    client = get_hindsight_client()

    try:
        await ensure_outcome_bank(client, bank_id)

        metadata = item["metadata"]

        document_tags = [
            "deal-intelligence",
            "deal-outcome",
            f"origin-{metadata['origin']}",
            f"source-{metadata['source_type']}",
            f"rationale-{metadata['rationale_verification']}",
        ]

        if metadata["source_type"] == "historical_import":
            document_tags.append("historical-import")

        response = await client.aretain_batch(
            bank_id=bank_id,
            items=[item],
            document_id=f"deal-outcome-{metadata['outcome_id']}",
            document_tags=document_tags,
            retain_async=False,
        )

        if getattr(response, "success", None) is not True:
            raise HindsightRetentionError(
                "Hindsight did not confirm successful retention."
            )

        if getattr(response, "bank_id", None) != bank_id:
            raise HindsightRetentionError(
                "Hindsight returned an unexpected bank ID."
            )

        if getattr(response, "var_async", None) is not False:
            raise HindsightRetentionError(
                "Hindsight did not confirm synchronous retention."
            )

        count = getattr(response, "items_count", None)

        if (
            not isinstance(count, int)
            or isinstance(count, bool)
            or count != 1
        ):
            raise HindsightRetentionError(
                "Hindsight did not confirm the expected memory count."
            )

        return count

    finally:
        client.close()


async def perform_provider_batch_submission(
    bank_id: str,
    items: list[dict],
) -> int:
    """
    Synchronously retain multiple independently identified outcomes.

    Each item has its own stable document ID, so one outcome cannot
    accidentally inherit another outcome's document identity.
    """

    if not items:
        raise ValueError("Cannot submit an empty outcome batch.")

    expected_count = len(items)

    for item in items:
        metadata = item.get("metadata", {})
        outcome_id = metadata.get("outcome_id")

        if not outcome_id:
            raise ValueError("Outcome item is missing its identity.")

        item["document_id"] = f"deal-outcome-{outcome_id}"

    client = get_hindsight_client()

    try:
        await ensure_outcome_bank(client, bank_id)

        response = await client.aretain_batch(
            bank_id=bank_id,
            items=items,
            retain_async=False,
        )

        if getattr(response, "success", None) is not True:
            raise HindsightRetentionError(
                "Hindsight did not confirm successful batch retention."
            )

        if getattr(response, "bank_id", None) != bank_id:
            raise HindsightRetentionError(
                "Hindsight returned an unexpected bank ID."
            )

        if getattr(response, "var_async", None) is not False:
            raise HindsightRetentionError(
                "Hindsight did not confirm synchronous batch retention."
            )

        count = getattr(response, "items_count", None)

        if (
            not isinstance(count, int)
            or isinstance(count, bool)
            or count != expected_count
        ):
            raise HindsightRetentionError(
                "Hindsight did not confirm the expected batch item count."
            )

        return count

    finally:
        client.close()


def load_sync_record(
    db: Session,
    tenant_id: UUID,
    record_id: UUID,
) -> DealOutcomeMemorySync | None:
    set_tenant_context(db, tenant_id)

    return db.execute(
        select(DealOutcomeMemorySync)
        .where(
            DealOutcomeMemorySync.id == record_id,
            DealOutcomeMemorySync.tenant_id == tenant_id,
        )
        .with_for_update()
    ).scalar_one_or_none()


def submit_record(
    db: Session,
    current_user: CurrentUser,
    outcome: DealOutcome,
    record: DealOutcomeMemorySync,
) -> OutcomeMemorySyncActionResponse:
    """
    Persist the attempt before contacting Hindsight.

    A pending record with zero attempts can be started safely.
    An attempted but unresolved submission is never blindly repeated.
    """

    item = build_outcome_memory_item(outcome)

    expected_bank_id = build_outcome_bank_id(
        current_user.tenant_id,
        outcome.origin,
    )

    if record.bank_id != expected_bank_id:
        raise HindsightRetentionError(
            "Outcome memory bank does not match the tenant and data origin."
        )

    bank_id = expected_bank_id
    operation_id = record.operation_id
    record_id = record.id
    outcome_id = outcome.id

    source_type = outcome.source_type
    origin = outcome.origin

    record.status = "processing"
    record.attempt_count += 1
    record.last_error = None
    record.updated_at = utc_now()

    attempt_number = record.attempt_count

    add_audit(
        db,
        current_user,
        outcome_id,
        "hindsight.outcome_memory_sync.started",
        {
            "operation_id": operation_id,
            "attempt": attempt_number,
            "origin": origin,
            "source_type": source_type,
        },
    )

    db.commit()

    try:
        retained_count = asyncio.run(
            perform_provider_submission(
                bank_id=bank_id,
                item=item,
            )
        )

    except (
        HindsightConfigurationError,
        HindsightSubmissionRejected,
    ) as exc:
        db.rollback()

        current = load_sync_record(
            db,
            current_user.tenant_id,
            record_id,
        )

        if current is None:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Could not recover the outcome sync record.",
            )

        if (
            current.operation_id == operation_id
            and current.attempt_count == attempt_number
        ):
            current.status = "failed"
            current.last_error = str(exc)[:2000]
            current.updated_at = utc_now()

            add_audit(
                db,
                current_user,
                outcome_id,
                "hindsight.outcome_memory_sync.failed",
                {
                    "operation_id": operation_id,
                    "attempt": attempt_number,
                    "error": str(exc)[:500],
                },
            )

            db.commit()
        else:
            db.rollback()

        logger.warning(
            "outcome_memory_sync_definite_failure",
            outcome_id=str(outcome_id),
            operation_id=operation_id,
            error=str(exc),
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "Hindsight rejected or could not configure the "
                "submission. Inspect the sync status before retrying."
            ),
        )

    except Exception as exc:
        db.rollback()

        current = load_sync_record(
            db,
            current_user.tenant_id,
            record_id,
        )

        if current is not None:
            if (
                current.operation_id == operation_id
                and current.attempt_count == attempt_number
            ):
                current.status = "pending"
                current.last_error = (
                    "Provider submission outcome is uncertain. "
                    "Investigate the existing operation before retrying."
                )
                current.updated_at = utc_now()

                add_audit(
                    db,
                    current_user,
                    outcome_id,
                    "hindsight.outcome_memory_sync.uncertain",
                    {
                        "operation_id": operation_id,
                        "attempt": attempt_number,
                    },
                )

                db.commit()
            else:
                db.rollback()
        else:
            db.rollback()

        logger.exception(
            "outcome_memory_sync_uncertain",
            outcome_id=str(outcome_id),
            operation_id=operation_id,
            error=str(exc),
        )

        raise HTTPException(
            status_code=502,
            detail=(
                "The Hindsight submission result is uncertain. "
                "The record remains pending. Investigate the "
                "provider-side result before retrying."
            ),
        )

    db.rollback()

    current = load_sync_record(
        db,
        current_user.tenant_id,
        record_id,
    )

    if (
        current is None
        or current.operation_id != operation_id
        or current.attempt_count != attempt_number
    ):
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=(
                "Provider confirmed retention, but the local sync "
                "record changed. Investigate before another submission."
            ),
        )

    current.status = "completed"
    current.submitted_memory_count = 1
    current.retained_memory_count = retained_count
    current.last_error = None
    current.synced_at = utc_now()
    current.updated_at = utc_now()

    add_audit(
        db,
        current_user,
        outcome_id,
        "hindsight.outcome_memory_sync.completed",
        {
            "operation_id": operation_id,
            "attempt": attempt_number,
            "retained_memory_count": retained_count,
            "bank_id": bank_id,
            "source_type": source_type,
        },
    )

    db.commit()

    set_tenant_context(db, current_user.tenant_id)
    db.refresh(current)

    logger.info(
        "outcome_memory_sync_completed",
        outcome_id=str(outcome_id),
        operation_id=operation_id,
        bank_id=bank_id,
        retained_memory_count=retained_count,
        source_type=source_type,
    )

    return to_action_response(
        current,
        "Outcome memory successfully retained by Hindsight.",
    )


def get_outcome(
    db: Session,
    current_user: CurrentUser,
    outcome_id: UUID,
) -> DealOutcome:
    set_tenant_context(db, current_user.tenant_id)

    outcome = db.execute(
        select(DealOutcome).where(
            DealOutcome.id == outcome_id,
            DealOutcome.tenant_id == current_user.tenant_id,
        )
    ).scalar_one_or_none()

    if outcome is None:
        raise HTTPException(
            status_code=404,
            detail="Deal outcome not found.",
        )

    return outcome


@router.post(
    "/{outcome_id}/memory-sync",
    response_model=OutcomeMemorySyncActionResponse,
)
def create_outcome_memory_sync(
    outcome_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        outcome = get_outcome(db, current_user, outcome_id)

        set_tenant_context(db, current_user.tenant_id)

        record = db.execute(
            select(DealOutcomeMemorySync)
            .where(
                DealOutcomeMemorySync.outcome_id == outcome_id,
                DealOutcomeMemorySync.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if record is not None:
            if record.status == "completed":
                return to_action_response(
                    record,
                    "This outcome has already been synchronized.",
                )

            if (
                record.status == "pending"
                and record.attempt_count == 0
            ):
                return submit_record(
                    db,
                    current_user,
                    outcome,
                    record,
                )

            if record.status in {"pending", "processing"}:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "An existing submission is unresolved. "
                        "Investigate the provider-side operation "
                        "before retrying."
                    ),
                )

            raise HTTPException(
                status_code=409,
                detail=(
                    "A previous attempt failed or was cancelled. "
                    "Use the retry endpoint after investigating "
                    "the failure."
                ),
            )

        bank_id = build_outcome_bank_id(
            current_user.tenant_id,
            outcome.origin,
        )

        record = DealOutcomeMemorySync(
            tenant_id=current_user.tenant_id,
            outcome_id=outcome.id,
            bank_id=bank_id,
            operation_id=str(uuid4()),
            status="pending",
            attempt_count=0,
            submitted_memory_count=0,
        )

        db.add(record)
        db.flush()

        add_audit(
            db,
            current_user,
            outcome.id,
            "hindsight.outcome_memory_sync.created",
            {
                "bank_id": bank_id,
                "origin": outcome.origin,
                "source_type": outcome.source_type,
            },
        )

        db.commit()

        set_tenant_context(db, current_user.tenant_id)
        db.refresh(record)
        db.refresh(outcome)

        return submit_record(
            db,
            current_user,
            outcome,
            record,
        )

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        logger.warning(
            "outcome_memory_sync_integrity_conflict",
            outcome_id=str(outcome_id),
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "An outcome memory synchronization record already "
                "exists or conflicts with a database constraint."
            ),
        )

    except Exception:
        db.rollback()
        logger.exception(
            "outcome_memory_sync_creation_failed",
            outcome_id=str(outcome_id),
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to initialize outcome memory synchronization.",
        )


@router.get(
    "/{outcome_id}/memory-sync",
    response_model=OutcomeMemorySyncResponse,
)
def get_outcome_memory_sync(
    outcome_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    get_outcome(db, current_user, outcome_id)

    set_tenant_context(db, current_user.tenant_id)

    record = db.execute(
        select(DealOutcomeMemorySync).where(
            DealOutcomeMemorySync.outcome_id == outcome_id,
            DealOutcomeMemorySync.tenant_id == current_user.tenant_id,
        )
    ).scalar_one_or_none()

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="No outcome memory synchronization record exists.",
        )

    return to_response(record)


@router.post(
    "/{outcome_id}/memory-sync/retry",
    response_model=OutcomeMemorySyncActionResponse,
)
def retry_outcome_memory_sync(
    outcome_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    try:
        outcome = get_outcome(db, current_user, outcome_id)

        set_tenant_context(db, current_user.tenant_id)

        record = db.execute(
            select(DealOutcomeMemorySync)
            .where(
                DealOutcomeMemorySync.outcome_id == outcome_id,
                DealOutcomeMemorySync.tenant_id == current_user.tenant_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if record is None:
            raise HTTPException(
                status_code=404,
                detail="No outcome memory synchronization record exists.",
            )

        if record.status not in {"failed", "cancelled"}:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Only failed or cancelled submissions can be retried. "
                    "Pending and processing submissions must be investigated."
                ),
            )

        if record.attempt_count >= MAX_ATTEMPTS:
            raise HTTPException(
                status_code=409,
                detail="The maximum number of submission attempts was reached.",
            )

        record.operation_id = str(uuid4())
        record.status = "pending"
        record.last_error = None
        record.updated_at = utc_now()

        db.commit()

        set_tenant_context(db, current_user.tenant_id)
        db.refresh(record)
        db.refresh(outcome)

        return submit_record(
            db,
            current_user,
            outcome,
            record,
        )

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        logger.exception(
            "outcome_memory_sync_retry_failed",
            outcome_id=str(outcome_id),
        )
        raise HTTPException(
            status_code=500,
            detail="Failed to retry outcome memory synchronization.",
        )


@router.post("/historical-import/recover")
def recover_historical_outcome_memories(
    batch_size: int = 10,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """
    Recover historical outcome memories using grouped synchronous
    Hindsight requests and stable per-outcome document IDs.

    Safety:
    - Completed records are never resubmitted.
    - Previously attempted pending records are treated as uncertain.
    - Processing records are not submitted again.
    - Failed records respect MAX_ATTEMPTS.
    - Only new or safely retryable records enter provider batches.
    """

    if not 1 <= batch_size <= 25 or offset < 0:
        raise HTTPException(
            status_code=400,
            detail="batch_size must be 1-25 and offset must be nonnegative.",
        )

    try:
        set_tenant_context(db, current_user.tenant_id)

        outcomes = db.execute(
            select(DealOutcome)
            .where(
                DealOutcome.tenant_id == current_user.tenant_id,
                DealOutcome.source_type == "historical_import",
                DealOutcome.source_dataset == "nouramoh-crm-sales-pipeline",
            )
            .order_by(DealOutcome.id)
            .offset(offset)
            .limit(batch_size)
        ).scalars().all()

        result = {
            "requested": len(outcomes),
            "completed": 0,
            "failed": 0,
            "uncertain": 0,
            "skipped_processing": 0,
            "skipped_completed": 0,
            "skipped_uncertain": 0,
            "skipped_max_attempts": 0,
            "details": [],
        }

        groups: dict[str, list[dict]] = {}

        # Prepare each eligible outcome independently.
        for outcome in outcomes:
            set_tenant_context(db, current_user.tenant_id)

            record = db.execute(
                select(DealOutcomeMemorySync)
                .where(
                    DealOutcomeMemorySync.tenant_id == current_user.tenant_id,
                    DealOutcomeMemorySync.outcome_id == outcome.id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            # Never duplicate an active submission.
            if record is not None and record.status == "processing":
                result["skipped_processing"] += 1
                continue

            # Never resubmit a locally confirmed completed outcome.
            if record is not None and record.status == "completed":
                result["skipped_completed"] += 1
                continue

            # A pending record with previous attempts is unresolved.
            # It must be investigated, not automatically resubmitted.
            if (
                record is not None
                and record.status == "pending"
                and record.attempt_count > 0
            ):
                result["skipped_uncertain"] += 1
                result["details"].append({
                    "outcome_id": str(outcome.id),
                    "status": "uncertain_review_required",
                })
                continue

            # Do not exceed the configured attempt limit.
            if (
                record is not None
                and record.status in {"failed", "cancelled"}
                and record.attempt_count >= MAX_ATTEMPTS
            ):
                result["skipped_max_attempts"] += 1
                result["details"].append({
                    "outcome_id": str(outcome.id),
                    "status": "maximum_attempts_reached",
                })
                continue

            bank_id = build_outcome_bank_id(
                current_user.tenant_id,
                outcome.origin,
            )

            if record is None:
                record = DealOutcomeMemorySync(
                    tenant_id=current_user.tenant_id,
                    outcome_id=outcome.id,
                    bank_id=bank_id,
                    operation_id=str(uuid4()),
                    status="pending",
                    attempt_count=0,
                    submitted_memory_count=0,
                )
                db.add(record)
                db.flush()

            if record.bank_id != bank_id:
                record.status = "failed"
                record.last_error = "Outcome memory bank mismatch."
                record.updated_at = utc_now()

                add_audit(
                    db,
                    current_user,
                    outcome.id,
                    "hindsight.outcome_memory_sync.recovery_failed",
                    {"reason": "bank_mismatch"},
                )
                db.commit()

                result["failed"] += 1
                result["details"].append({
                    "outcome_id": str(outcome.id),
                    "status": "bank_mismatch",
                })
                continue

            # Build and validate the item before marking it processing.
            try:
                item = build_outcome_memory_item(outcome)

            except Exception as exc:
                record.status = "failed"
                record.last_error = (
                    f"Outcome memory validation failed: {str(exc)[:1800]}"
                )
                record.updated_at = utc_now()

                add_audit(
                    db,
                    current_user,
                    outcome.id,
                    "hindsight.outcome_memory_sync.recovery_failed",
                    {
                        "reason": "outcome_validation_failed",
                        "error": str(exc)[:500],
                    },
                )
                db.commit()

                result["failed"] += 1
                result["details"].append({
                    "outcome_id": str(outcome.id),
                    "status": "outcome_validation_failed",
                })
                continue

            operation_id = str(uuid4())

            record.operation_id = operation_id
            record.status = "processing"
            record.attempt_count += 1
            record.last_error = None
            record.updated_at = utc_now()

            entry = {
                "outcome_id": outcome.id,
                "record_id": record.id,
                "operation_id": operation_id,
                "attempt_number": record.attempt_count,
                "item": item,
                "bank_id": bank_id,
            }

            add_audit(
                db,
                current_user,
                outcome.id,
                "hindsight.outcome_memory_sync.recovery_started",
                {
                    "operation_id": operation_id,
                    "attempt": record.attempt_count,
                    "document_id": f"deal-outcome-{outcome.id}",
                    "source_dataset": outcome.source_dataset,
                },
            )

            # Persist the processing marker before provider interaction.
            db.commit()

            groups.setdefault(bank_id, []).append(entry)

        # One synchronous provider request per bank group.
        for bank_id, entries in groups.items():
            items = [entry["item"] for entry in entries]

            try:
                retained_count = asyncio.run(
                    perform_provider_batch_submission(
                        bank_id=bank_id,
                        items=items,
                    )
                )

            except Exception as exc:
                # These errors indicate that the provider submission
                # was rejected or could not be configured before retention.
                definite_rejection = isinstance(
                    exc,
                    (
                        HindsightBankError,
                        HindsightConfigurationError,
                        HindsightSubmissionRejected,
                    ),
                )

                for entry in entries:
                    db.rollback()

                    current = load_sync_record(
                        db,
                        current_user.tenant_id,
                        entry["record_id"],
                    )

                    if current is None or (
                        current.operation_id != entry["operation_id"]
                        or current.attempt_count != entry["attempt_number"]
                    ):
                        result["uncertain"] += 1
                        result["details"].append({
                            "outcome_id": str(entry["outcome_id"]),
                            "status": "local_record_conflict",
                        })
                        continue

                    current.status = (
                        "failed" if definite_rejection else "pending"
                    )

                    current.last_error = (
                        str(exc)[:2000]
                        if definite_rejection
                        else (
                            "Batch submission result uncertain; "
                            "investigate provider before retrying."
                        )
                    )

                    current.updated_at = utc_now()

                    add_audit(
                        db,
                        current_user,
                        entry["outcome_id"],
                        (
                            "hindsight.outcome_memory_sync.recovery_failed"
                            if definite_rejection
                            else "hindsight.outcome_memory_sync.recovery_uncertain"
                        ),
                        {
                            "operation_id": entry["operation_id"],
                            "error": str(exc)[:500],
                        },
                    )

                    db.commit()

                    status = (
                        "failed" if definite_rejection else "uncertain"
                    )

                    result[status] += 1
                    result["details"].append({
                        "outcome_id": str(entry["outcome_id"]),
                        "status": status,
                    })

                continue

            # Hindsight confirmed the entire synchronous batch.
            # Update each local record separately.
            for entry in entries:
                db.rollback()

                current = load_sync_record(
                    db,
                    current_user.tenant_id,
                    entry["record_id"],
                )

                if current is None or (
                    current.operation_id != entry["operation_id"]
                    or current.attempt_count != entry["attempt_number"]
                ):
                    result["uncertain"] += 1
                    result["details"].append({
                        "outcome_id": str(entry["outcome_id"]),
                        "status": "local_record_conflict",
                    })
                    continue

                current.status = "completed"
                current.submitted_memory_count = 1
                current.retained_memory_count = 1
                current.synced_at = utc_now()
                current.updated_at = utc_now()
                current.last_error = None

                add_audit(
                    db,
                    current_user,
                    entry["outcome_id"],
                    "hindsight.outcome_memory_sync.recovery_completed",
                    {
                        "operation_id": entry["operation_id"],
                        "bank_id": bank_id,
                        "retained_memory_count": 1,
                        "document_id": (
                            f"deal-outcome-{entry['outcome_id']}"
                        ),
                        "batch_size": len(entries),
                    },
                )

                db.commit()

                result["completed"] += 1
                result["details"].append({
                    "outcome_id": str(entry["outcome_id"]),
                    "status": "completed",
                    "retained_memory_count": 1,
                })

        result["next_offset"] = offset + len(outcomes)
        result["finished"] = len(outcomes) == 0

        return result

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        logger.exception("historical_outcome_recovery_failed")
        raise HTTPException(
            status_code=500,
            detail="Historical outcome recovery batch failed.",
        )
