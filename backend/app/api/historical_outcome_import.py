from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import AuditLog, DealOutcome, Interaction, Opportunity

logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/outcomes",
    tags=["Historical Outcome Import"],
)

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500

REQUIRED_COLUMNS = {
    "opportunity_id",
    "source_record_id",
    "outcome",
    "origin",
    "outcome_at",
}

OPTIONAL_COLUMNS = {
    "source_interaction_id",
    "reason",
}

ALLOWED_COLUMNS = REQUIRED_COLUMNS | OPTIONAL_COLUMNS


def parse_timestamp(value: str, row_number: int) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=422,
            detail=f"Row {row_number}: invalid outcome_at timestamp.",
        )

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise HTTPException(
            status_code=422,
            detail=f"Row {row_number}: outcome_at requires a timezone.",
        )

    return parsed.astimezone(UTC)


def parse_uuid(value: str, field: str, row_number: int) -> UUID:
    try:
        return UUID(value.strip())
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(
            status_code=422,
            detail=f"Row {row_number}: invalid {field}.",
        )


@router.post(
    "/historical-import",
    status_code=status.HTTP_201_CREATED,
)
def import_historical_outcomes(
    csv_content: str = Body(..., media_type="text/csv"),
    source_dataset: str = Query(..., min_length=1, max_length=120),
    rights_confirmed: bool = Query(...),
    rights_basis: str = Query(..., min_length=3, max_length=500),
    current_user: CurrentUser = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    """
    Import explicitly mapped historical outcomes.

    Each CSV row must reference an existing opportunity in the
    authenticated tenant. Existing outcomes are never overwritten.

    All rows and audit records are committed atomically.
    """

    if not rights_confirmed:
        raise HTTPException(
            status_code=422,
            detail="Dataset usage rights must be confirmed.",
        )

    source_dataset = source_dataset.strip()
    rights_basis = rights_basis.strip()

    if not source_dataset or not rights_basis:
        raise HTTPException(
            status_code=422,
            detail="Dataset identifier and rights basis are required.",
        )

    if len(csv_content.encode("utf-8")) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail="CSV exceeds the 2 MB import limit.",
        )

    try:
        reader = csv.DictReader(
            io.StringIO(csv_content.lstrip("\ufeff"))
        )

        headers = reader.fieldnames

        if not headers:
            raise HTTPException(
                status_code=422,
                detail="CSV header row is missing.",
            )

        if len(headers) != len(set(headers)):
            raise HTTPException(
                status_code=422,
                detail="CSV contains duplicate column names.",
            )

        header_set = set(headers)

        missing = REQUIRED_COLUMNS - header_set
        unknown = header_set - ALLOWED_COLUMNS

        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Missing required columns: {sorted(missing)}",
            )

        if unknown:
            raise HTTPException(
                status_code=422,
                detail=f"Unsupported columns: {sorted(unknown)}",
            )

        rows = []
        seen_source_records = set()
        seen_opportunities = set()

        for row_number, raw in enumerate(reader, start=2):
            if row_number > MAX_ROWS + 1:
                raise HTTPException(
                    status_code=413,
                    detail=f"CSV exceeds the {MAX_ROWS}-row limit.",
                )

            if None in raw:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: malformed CSV columns.",
                )

            if not any(
                value and value.strip()
                for value in raw.values()
                if isinstance(value, str)
            ):
                continue

            opportunity_id = parse_uuid(
                raw.get("opportunity_id"),
                "opportunity_id",
                row_number,
            )

            outcome = (raw.get("outcome") or "").strip().lower()
            origin = (raw.get("origin") or "").strip().lower()
            source_record_id = (
                raw.get("source_record_id") or ""
            ).strip()

            if outcome not in {"won", "lost", "stalled"}:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: unsupported outcome.",
                )

            if origin not in {"real", "synthetic"}:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: unsupported origin.",
                )

            if not source_record_id or len(source_record_id) > 200:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: invalid source_record_id.",
                )

            source_key = (source_dataset, source_record_id)

            if source_key in seen_source_records:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: duplicate source_record_id.",
                )

            if opportunity_id in seen_opportunities:
                raise HTTPException(
                    status_code=422,
                    detail=f"Row {row_number}: duplicate opportunity_id.",
                )

            seen_source_records.add(source_key)
            seen_opportunities.add(opportunity_id)

            interaction_value = (
                raw.get("source_interaction_id") or ""
            ).strip()

            source_interaction_id = (
                parse_uuid(
                    interaction_value,
                    "source_interaction_id",
                    row_number,
                )
                if interaction_value
                else None
            )

            reason_value = (raw.get("reason") or "").strip()
            reason = reason_value or None

            if reason is not None and not 10 <= len(reason) <= 5000:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Row {row_number}: reason must contain "
                        "10–5000 characters."
                    ),
                )

            outcome_at = parse_timestamp(
                raw.get("outcome_at"),
                row_number,
            )

            rows.append({
                "row_number": row_number,
                "opportunity_id": opportunity_id,
                "source_record_id": source_record_id,
                "outcome": outcome,
                "origin": origin,
                "outcome_at": outcome_at,
                "source_interaction_id": source_interaction_id,
                "reason": reason,
            })

        if not rows:
            raise HTTPException(
                status_code=422,
                detail="CSV contains no importable records.",
            )

        # Lock and validate every opportunity before inserting anything.
        opportunity_ids = [
            row["opportunity_id"] for row in rows
        ]

        opportunities = db.scalars(
            select(Opportunity)
            .where(
                Opportunity.tenant_id == current_user.tenant_id,
                Opportunity.id.in_(opportunity_ids),
            )
            .with_for_update()
        ).all()

        opportunity_map = {
            item.id: item for item in opportunities
        }

        if len(opportunity_map) != len(opportunity_ids):
            raise HTTPException(
                status_code=422,
                detail=(
                    "One or more opportunities do not exist "
                    "in the authenticated tenant."
                ),
            )

        for row in rows:
            opportunity = opportunity_map[row["opportunity_id"]]

            if opportunity.learning_origin != row["origin"]:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Row {row['row_number']}: outcome origin "
                        "does not match opportunity learning origin."
                    ),
                )

            interaction_id = row["source_interaction_id"]

            if interaction_id is not None:
                interaction = db.scalar(
                    select(Interaction).where(
                        Interaction.id == interaction_id,
                        Interaction.tenant_id == current_user.tenant_id,
                        Interaction.opportunity_id == row["opportunity_id"],
                    )
                )

                if interaction is None:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"Row {row['row_number']}: source interaction "
                            "does not belong to this opportunity and tenant."
                        ),
                    )

        existing_outcomes = db.scalars(
            select(DealOutcome).where(
                DealOutcome.tenant_id == current_user.tenant_id,
                DealOutcome.opportunity_id.in_(opportunity_ids),
            )
        ).all()

        if existing_outcomes:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Import rejected: one or more opportunities "
                    "already have recorded outcomes. No rows were imported."
                ),
            )

        existing_source_records = db.scalars(
            select(DealOutcome).where(
                DealOutcome.tenant_id == current_user.tenant_id,
                DealOutcome.source_type == "historical_import",
                DealOutcome.source_dataset == source_dataset,
                DealOutcome.source_record_id.in_([
                    row["source_record_id"] for row in rows
                ]),
            )
        ).all()

        if existing_source_records:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Import rejected: one or more source records "
                    "have already been imported."
                ),
            )

        batch_id = uuid4()
        created = []

        for row in rows:
            outcome_record = DealOutcome(
                tenant_id=current_user.tenant_id,
                opportunity_id=row["opportunity_id"],
                source_interaction_id=row["source_interaction_id"],
                recorded_by=current_user.id,
                outcome=row["outcome"],
                origin=row["origin"],
                reason=row["reason"],
                rationale_verification=(
                    "user_reported_unverified"
                    if row["reason"]
                    else "not_provided"
                ),
                source_type="historical_import",
                source_dataset=source_dataset,
                source_record_id=row["source_record_id"],
                outcome_at=row["outcome_at"],
            )

            db.add(outcome_record)
            created.append(outcome_record)

        db.flush()

        for outcome_record in created:
            db.add(
                AuditLog(
                    tenant_id=current_user.tenant_id,
                    actor_user_id=current_user.id,
                    action="deal_outcome.historical_imported",
                    resource_type="deal_outcome",
                    resource_id=str(outcome_record.id),
                    details={
                        "batch_id": str(batch_id),
                        "source_dataset": source_dataset,
                        "source_record_id": (
                            outcome_record.source_record_id
                        ),
                        "opportunity_id": str(
                            outcome_record.opportunity_id
                        ),
                        "outcome": outcome_record.outcome,
                        "origin": outcome_record.origin,
                        "rationale_verification": (
                            outcome_record.rationale_verification
                        ),
                        "rights_confirmed": True,
                        "rights_basis": rights_basis,
                    },
                )
            )

        db.commit()

        result = {
            "status": "imported",
            "batch_id": str(batch_id),
            "source_dataset": source_dataset,
            "imported_count": len(created),
            "outcomes": [
                {
                    "outcome_id": str(item.id),
                    "opportunity_id": str(item.opportunity_id),
                    "source_record_id": item.source_record_id,
                    "outcome": item.outcome,
                    "origin": item.origin,
                    "rationale_verification": (
                        item.rationale_verification
                    ),
                }
                for item in created
            ],
        }

        logger.info(
            "historical_outcomes_imported",
            tenant_id=str(current_user.tenant_id),
            batch_id=str(batch_id),
            source_dataset=source_dataset,
            imported_count=len(created),
        )

        return result

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        logger.warning(
            "historical_outcome_import_conflict",
            tenant_id=str(current_user.tenant_id),
            source_dataset=source_dataset,
        )
        raise HTTPException(
            status_code=409,
            detail=(
                "Import conflicted with an existing database constraint. "
                "No rows were committed."
            ),
        )

    except Exception:
        db.rollback()
        logger.exception(
            "historical_outcome_import_failed",
            tenant_id=str(current_user.tenant_id),
        )
        raise HTTPException(
            status_code=500,
            detail="Historical outcome import failed.",
        )