
from datetime import datetime, timezone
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
    Interaction,
    InteractionEvidence,
)
from backend.app.schemas.evidence import (
    EvidenceExtractionResponse,
    EvidenceResponse,
)
from backend.app.services.evidence_extractor import (
    EvidenceExtractionError,
    extract_evidence,
)


router = APIRouter(tags=["Business Evidence"])
logger = structlog.get_logger(__name__)


def set_tenant_context(db: Session, tenant_id: UUID) -> None:
    """
    Establish transaction-local PostgreSQL RLS tenant context.

    This must be called again after a transaction rollback because
    set_config(..., true) is scoped to the current transaction.
    """
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


def lock_interaction_evidence(
    db: Session,
    tenant_id: UUID,
    interaction_id: UUID,
) -> None:
    """
    Serialize evidence persistence for one tenant/interaction pair.

    PostgreSQL transaction-scoped advisory locks are automatically
    released when the transaction commits or rolls back.
    """
    lock_key = f"dealmind:evidence:{tenant_id}:{interaction_id}"

    db.execute(
        text(
            "SELECT pg_advisory_xact_lock("
            "hashtextextended(:lock_key, 0)"
            ")"
        ),
        {"lock_key": lock_key},
    )


@router.post(
    "/interactions/{interaction_id}/extract-evidence",
    response_model=EvidenceExtractionResponse,
)
def extract_interaction_evidence(
    interaction_id: UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvidenceExtractionResponse:
    """
    Extract structured evidence from an interaction transcript.

    Workflow:
    1. Retrieve the interaction using tenant-scoped access.
    2. End the read transaction before calling the AI provider.
    3. Extract evidence from the captured transcript.
    4. Restore tenant RLS context.
    5. Acquire a transaction-scoped advisory lock.
    6. Revalidate the interaction and transcript.
    7. Prevent duplicate evidence persistence.
    8. Persist evidence and audit log atomically.
    """

    # ---------------------------------------------------------
    # 1. Retrieve interaction under the authenticated tenant.
    # ---------------------------------------------------------
    interaction = db.scalar(
        select(Interaction).where(
            Interaction.id == interaction_id,
            Interaction.tenant_id == current_user.tenant_id,
        )
    )

    if interaction is None:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Interaction not found.",
        )

    transcript = interaction.transcript

    if not transcript or not transcript.strip():
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="This interaction has no transcript.",
        )

    # ---------------------------------------------------------
    # 2. Release the read transaction before external AI work.
    # ---------------------------------------------------------
    # Authentication established transaction-local tenant context.
    # This rollback clears that context, so it must be restored
    # before subsequent tenant-protected database operations.
    db.rollback()

    # ---------------------------------------------------------
    # 3. Extract evidence using the external AI provider.
    # ---------------------------------------------------------
    try:
        model_name, extracted_items = extract_evidence(transcript)

    except EvidenceExtractionError as exc:
        logger.warning(
            "interaction_evidence_extraction_failed",
            interaction_id=str(interaction_id),
            reason=str(exc),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    # ---------------------------------------------------------
    # 4. Persist evidence under restored tenant context.
    # ---------------------------------------------------------
    try:
        # Restore transaction-local RLS context after rollback.
        set_tenant_context(
            db,
            current_user.tenant_id,
        )

        # Serialize persistence for this tenant/interaction pair.
        lock_interaction_evidence(
            db,
            current_user.tenant_id,
            interaction_id,
        )

        # -----------------------------------------------------
        # 5. Recheck interaction after acquiring the lock.
        # -----------------------------------------------------
        current_interaction = db.scalar(
            select(Interaction).where(
                Interaction.id == interaction_id,
                Interaction.tenant_id == current_user.tenant_id,
            )
        )

        if current_interaction is None:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Interaction not found.",
            )

        # Prevent persistence if the transcript changed while
        # the external AI extraction request was running.
        if current_interaction.transcript != transcript:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "The interaction transcript changed during extraction. "
                    "Please run extraction again."
                ),
            )

        # -----------------------------------------------------
        # 6. Check for previously persisted evidence.
        # -----------------------------------------------------
        existing_evidence = db.scalar(
            select(InteractionEvidence.id)
            .where(
                InteractionEvidence.interaction_id == interaction_id,
                InteractionEvidence.tenant_id == current_user.tenant_id,
            )
            .limit(1)
        )

        if existing_evidence is not None:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Evidence already exists for this interaction. "
                    "Re-extraction is not enabled."
                ),
            )

        # -----------------------------------------------------
        # 7. Persist extracted evidence.
        # -----------------------------------------------------
        for item in extracted_items:
            db.add(
                InteractionEvidence(
                    tenant_id=current_user.tenant_id,
                    interaction_id=interaction_id,
                    evidence_type=item.evidence_type,
                    content=item.content,
                    source_start=item.source_start,
                    source_end=item.source_end,
                    confidence=item.confidence,
                    evidence_metadata=item.evidence_metadata,
                )
            )

        # -----------------------------------------------------
        # 8. Persist audit log in the same transaction.
        # -----------------------------------------------------
        db.add(
            AuditLog(
                tenant_id=current_user.tenant_id,
                actor_user_id=current_user.id,
                action="interaction.evidence_extracted",
                resource_type="interaction",
                resource_id=str(interaction_id),
                details={
                    "evidence_count": len(extracted_items),
                    "extraction_provider": "groq",
                    "extraction_model": model_name,
                    "source_quote_verification": (
                        "exact_unique_transcript_match"
                    ),
                    "semantic_verification": (
                        "not_independently_verified"
                    ),
                },
            )
        )

        # Evidence and audit record commit atomically.
        db.commit()

    except HTTPException:
        raise

    except IntegrityError as exc:
        db.rollback()

        logger.exception(
            "interaction_evidence_persistence_conflict",
            interaction_id=str(interaction_id),
        )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Evidence persistence conflict.",
        ) from exc

    except Exception as exc:
        db.rollback()

        logger.exception(
            "interaction_evidence_persistence_failed",
            interaction_id=str(interaction_id),
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save extracted evidence.",
        ) from exc

    # ---------------------------------------------------------
    # 9. Log successful extraction.
    # ---------------------------------------------------------
    logger.info(
        "interaction_evidence_extracted",
        interaction_id=str(interaction_id),
        evidence_count=len(extracted_items),
    )

    # ---------------------------------------------------------
    # 10. Return extraction response.
    # ---------------------------------------------------------
    return EvidenceExtractionResponse(
        interaction_id=interaction_id,
        evidence=extracted_items,
        extraction_model=model_name,
        extracted_at=datetime.now(timezone.utc),
    )
