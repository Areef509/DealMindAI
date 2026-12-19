
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from hindsight_client import Hindsight
from hindsight_client_api.exceptions import ApiException

from backend.app.core.config import get_settings


BANK_NAME = "DealMind Opportunity Memory"
OUTCOME_BANK_NAME = "DealMind Cross-Deal Outcome Memory"


ALLOWED_EVIDENCE_TYPES = {
    "requirement",
    "objection",
    "commitment",
    "stakeholder",
    "competitor",
    "budget",
    "timeline",
    "pain_point",
    "decision_criteria",
    "risk",
    "other",
}
REFLECT_MISSION = """..."""

RETAIN_MISSION = """
Retain useful information about this specific B2B sales opportunity.

Preserve customer requirements, objections, commitments, stakeholder
information, timelines, risks, decision criteria, competitors,
and commercial discussions.

STRICT EVIDENCE AND PROVENANCE RULES:

1. Preserve the distinction between original verified evidence
   and AI-generated summaries or interpretations.

2. An original quotation is verified only when its exact wording
   has been checked against the original stored interaction transcript.

3. Never label an inferred statement, paraphrase, summary,
   generated observation, or interpretation as verified evidence.

4. Never assign or imply the verified-evidence classification
   to information without independent source verification.

5. Preserve uncertainty, source context, interaction timing,
   and provenance whenever available.

6. Do not invent customer statements, commitments, preferences,
   historical events, or causal explanations.

7. If information cannot be independently verified, retain it
   only as contextual information with its uncertainty preserved.

8. Do not convert assumptions into confirmed customer facts.
"""


OBSERVATIONS_MISSION = """
Consolidate recurring customer requirements, unresolved objections,
stakeholder priorities, commitments, and changes in deal status.

STRICT OBSERVATION CLASSIFICATION:

1. Observations are derived contextual memories, not original
   source quotations.

2. Never classify a generated observation as verified-evidence.

3. Never imply that a generated observation was directly stated
   by a customer or independently verified against a transcript.

4. Preserve uncertainty and distinguish:
   - Original source-verified information.
   - AI-generated summaries.
   - Inferences and interpretations.
   - Unknown or unverified information.

5. Do not invent historical events, customer preferences,
   commitments, or causal explanations.

6. Preserve meaningful changes across interactions without
   converting inferred patterns into confirmed facts.

7. When source verification is unavailable, keep the observation
   explicitly unverified and contextual.
"""


# Separate missions for tenant-scoped cross-deal outcome learning.
# These do not replace or modify the opportunity-specific missions above.

OUTCOME_REFLECT_MISSION = """
You are DealMind's cross-deal B2B sales outcome learning agent.

Learn from recorded deal outcomes across different opportunities
within the same tenant and learning origin.

Identify recurring patterns associated with won, lost, and stalled deals.

Distinguish explicitly between:
1. Recorded outcome classifications.
2. User-reported explanations.
3. Independently verified explanations.
4. Missing or unavailable explanations.
5. AI-generated interpretations and correlations.

A recorded outcome classification is evidence of the recorded result.
A user-reported rationale is not independently verified.
A missing rationale must remain unknown.

Never invent customer statements, causes, commitments,
historical events, or explanations.

Use historical outcomes as contextual evidence,
not as guaranteed predictions about future deals.

Preserve provenance and uncertainty when reflecting on patterns.
"""


OUTCOME_RETAIN_MISSION = """
Retain factual information about recorded B2B deal outcomes.

Preserve:
- The recorded outcome classification.
- The outcome date.
- The data origin and provenance.
- The source record identity when available.
- Any explicitly supplied rationale.
- The verification status of that rationale.

Never invent missing rationales or causal explanations.

Distinguish user-reported information from independently verified
information and from unavailable information.

Keep synthetic and real learning origins separate.
Do not convert correlations into proven causes.
"""


OUTCOME_OBSERVATIONS_MISSION = """
Identify recurring patterns across recorded won, lost, and stalled deals.

Preserve the provenance and verification status of source information.

Distinguish:
- Recorded outcome facts.
- User-reported explanations.
- Independently verified explanations.
- Missing explanations.
- AI-generated interpretations.

Separate correlations from proven causes.

Do not generalize from insufficient evidence.
Do not invent missing explanations or customer preferences.
Do not treat synthetic outcomes as production-real outcomes.
"""


class HindsightConfigurationError(RuntimeError):
    """Raised when Hindsight configuration is unavailable."""


class HindsightRetentionError(RuntimeError):
    """Raised when retention cannot be safely confirmed."""


class HindsightSubmissionRejected(HindsightRetentionError):
    """Raised when Hindsight definitively rejects a retention request."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code


class HindsightBankError(RuntimeError):
    """Raised when Hindsight memory bank setup cannot be confirmed."""


def get_hindsight_client() -> Hindsight:
    """Create a configured Hindsight client without exposing credentials."""
    settings = get_settings()

    if not settings.hindsight_api_url:
        raise HindsightConfigurationError(
            "Hindsight API URL is not configured."
        )

    if not settings.hindsight_api_key:
        raise HindsightConfigurationError(
            "Hindsight API key is not configured."
        )

    base_url = settings.hindsight_api_url.rstrip("/")

    if not base_url.startswith("https://"):
        raise HindsightConfigurationError(
            "Hindsight must use an HTTPS endpoint."
        )

    return Hindsight(
        base_url=base_url,
        api_key=settings.hindsight_api_key,
        timeout=60.0,
        max_attempts=2,
    )


def build_opportunity_bank_id(
    tenant_id: UUID,
    opportunity_id: UUID,
) -> str:
    """Build a deterministic tenant-isolated bank ID from database UUIDs."""
    if not isinstance(tenant_id, UUID):
        raise ValueError("A valid tenant UUID is required.")

    if not isinstance(opportunity_id, UUID):
        raise ValueError("A valid opportunity UUID is required.")

    return f"deal-{tenant_id.hex}-{opportunity_id.hex}"


def build_retention_operation_id(
    interaction_id: UUID,
    attempt_number: int,
) -> str:
    """Build a deterministic local correlation UUID for each attempt."""
    from uuid import NAMESPACE_URL, uuid5

    if not isinstance(interaction_id, UUID):
        raise ValueError("A valid interaction UUID is required.")

    if (
        not isinstance(attempt_number, int)
        or isinstance(attempt_number, bool)
        or attempt_number < 1
    ):
        raise ValueError("Attempt number must be at least 1.")

    operation_key = (
        f"dealmind:retain:{interaction_id}:attempt:{attempt_number}"
    )

    return str(uuid5(NAMESPACE_URL, operation_key))


def build_outcome_bank_id(
    tenant_id: UUID,
    origin: str,
) -> str:
    """
    Build a deterministic outcome-learning bank ID.

    Each tenant receives separate banks for real and synthetic outcomes.
    """
    if not isinstance(tenant_id, UUID):
        raise ValueError("A valid tenant UUID is required.")

    if origin not in {"real", "synthetic"}:
        raise ValueError("Outcome origin must be real or synthetic.")

    return f"tenant-{origin}-{tenant_id.hex}"


async def ensure_opportunity_bank(
    client: Hindsight,
    bank_id: str,
) -> Any:
    """Create or update the opportunity-specific memory bank."""
    if (
        not isinstance(bank_id, str)
        or not bank_id.strip()
        or len(bank_id) > 120
    ):
        raise HindsightBankError(
            "The opportunity memory bank ID is invalid."
        )

    try:
        return await client.acreate_bank(
            bank_id=bank_id,
            name=BANK_NAME,
            reflect_mission=REFLECT_MISSION,
            retain_mission=RETAIN_MISSION,
            retain_extraction_mode="concise",
            enable_observations=True,
            observations_mission=OBSERVATIONS_MISSION,
            enable_text_search=True,
            enable_temporal_retrieval=True,
            enable_graph_retrieval=True,
            enable_reranking=True,
        )

    except ApiException as exc:
        provider_status = getattr(exc, "status", None)

        if provider_status is not None and 400 <= provider_status < 500:
            raise HindsightBankError(
                f"Hindsight rejected opportunity bank setup "
                f"(HTTP {provider_status})."
            ) from exc

        raise HindsightBankError(
            "Unable to confirm opportunity bank setup."
        ) from exc

    except Exception as exc:
        raise HindsightBankError(
            "Unable to confirm opportunity bank setup."
        ) from exc


async def ensure_outcome_bank(
    client: Hindsight,
    bank_id: str,
) -> Any:
    """
    Create or update a tenant-scoped cross-deal outcome memory bank.

    Outcome learning uses separate missions from opportunity memory.
    The bank ID must be generated using build_outcome_bank_id().
    """
    if (
        not isinstance(bank_id, str)
        or not bank_id.strip()
        or len(bank_id) > 120
    ):
        raise HindsightBankError(
            "The outcome memory bank ID is invalid."
        )

    try:
        return await client.acreate_bank(
            bank_id=bank_id,
            name=OUTCOME_BANK_NAME,
            reflect_mission=OUTCOME_REFLECT_MISSION,
            retain_mission=OUTCOME_RETAIN_MISSION,
            retain_extraction_mode="concise",
            enable_observations=True,
            observations_mission=OUTCOME_OBSERVATIONS_MISSION,
            enable_text_search=True,
            enable_temporal_retrieval=True,
            enable_graph_retrieval=True,
            enable_reranking=True,
        )

    except ApiException as exc:
        provider_status = getattr(exc, "status", None)

        if provider_status is not None and 400 <= provider_status < 500:
            raise HindsightBankError(
                f"Hindsight rejected outcome bank setup "
                f"(HTTP {provider_status})."
            ) from exc

        raise HindsightBankError(
            "Unable to confirm outcome bank setup."
        ) from exc

    except Exception as exc:
        raise HindsightBankError(
            "Unable to confirm outcome bank setup."
        ) from exc


def build_verified_memory_items(
    transcript: str,
    evidence_records: list,
    interaction_id: UUID,
    interaction_occurred_at: datetime,
) -> list[dict[str, Any]]:
    """Build Hindsight items from source-verified quotations."""

    if not isinstance(transcript, str) or not transcript.strip():
        raise HindsightRetentionError(
            "A valid interaction transcript is required."
        )

    if not isinstance(interaction_id, UUID):
        raise HindsightRetentionError(
            "A valid interaction ID is required."
        )

    if (
        not isinstance(interaction_occurred_at, datetime)
        or interaction_occurred_at.tzinfo is None
        or interaction_occurred_at.utcoffset() is None
    ):
        raise HindsightRetentionError(
            "Interaction timestamp must include timezone information."
        )

    if not evidence_records:
        raise HindsightRetentionError(
            "No persisted evidence records were provided."
        )

    timestamp = interaction_occurred_at.astimezone(timezone.utc)

    items: list[dict[str, Any]] = []
    seen_evidence_ids: set[str] = set()

    for evidence in evidence_records:
        evidence_id = str(evidence.id)

        if evidence_id in seen_evidence_ids:
            continue

        evidence_type = evidence.evidence_type
        metadata = evidence.evidence_metadata or {}

        if evidence_type not in ALLOWED_EVIDENCE_TYPES:
            continue

        if not isinstance(metadata, dict):
            continue

        source_quote = metadata.get("source_quote")

        if not isinstance(source_quote, str) or not source_quote:
            continue

        if metadata.get("verification") != "exact_quote_match":
            continue

        if metadata.get("source_quote_verification") not in {
            None,
            "exact_unique_transcript_match",
        }:
            continue

        source_start = evidence.source_start
        source_end = evidence.source_end

        if (
            not isinstance(source_start, int)
            or isinstance(source_start, bool)
            or not isinstance(source_end, int)
            or isinstance(source_end, bool)
        ):
            continue

        if (
            source_start < 0
            or source_end <= source_start
            or source_end > len(transcript)
        ):
            continue

        if transcript[source_start:source_end] != source_quote:
            continue

        items.append(
            {
                "content": (
                    "Original transcript quotation:\n"
                    f"{source_quote}"
                ),
                "timestamp": timestamp,
                "context": (
                    "Original quotation from a stored B2B sales "
                    "interaction transcript. The quotation was "
                    "matched exactly against the source transcript. "
                    "Do not infer speaker identity or business facts "
                    "that are not present in the quotation."
                ),
                "metadata": {
                    "evidence_id": evidence_id,
                    "interaction_id": str(interaction_id),
                    "source_start": str(source_start),
                    "source_end": str(source_end),
                    "source_verification": "exact_quote_match",
                    "content_kind": "original_source_quotation",
                    "interaction_occurred_at": timestamp.isoformat(),
                },
                "tags": [
                    "deal-intelligence",
                    "source-verified-quote",
                ],
            }
        )

        seen_evidence_ids.add(evidence_id)

    if not items:
        raise HindsightRetentionError(
            "No evidence passed source verification."
        )

    return items




async def submit_interaction_evidence(
    client: Hindsight,
    bank_id: str,
    interaction_id: UUID,
    transcript: str,
    evidence_records: list,
    interaction_occurred_at: datetime,
    operation_id: str,
) -> dict[str, Any]:
    """Retain source-verified interaction quotations."""

    if not isinstance(operation_id, str) or not operation_id.strip():
        raise HindsightRetentionError(
            "A valid local retention correlation ID is required."
        )

    try:
        UUID(operation_id)
    except (ValueError, TypeError, AttributeError) as exc:
        raise HindsightRetentionError(
            "The local retention correlation ID must be a valid UUID."
        ) from exc

    items = build_verified_memory_items(
        transcript=transcript,
        evidence_records=evidence_records,
        interaction_id=interaction_id,
        interaction_occurred_at=interaction_occurred_at,
    )

    # Keep the same document ID across retries.
    document_id = f"interaction-{interaction_id.hex}"

    try:
        response = await client.aretain_batch(
            bank_id=bank_id,
            items=items,
            document_id=document_id,
            document_tags=[
                "deal-intelligence",
                "interaction-evidence",
            ],
            retain_async=False,
        )

    except ApiException as exc:
        provider_status = getattr(exc, "status", None)

        if (
            provider_status is not None
            and 400 <= provider_status < 500
            and provider_status != 409
        ):
            raise HindsightSubmissionRejected(
                f"Hindsight rejected the retention request "
                f"(HTTP {provider_status}).",
                status_code=provider_status,
            ) from exc

        raise HindsightRetentionError(
            "Hindsight retention outcome is uncertain. "
            "Investigate the interaction document before retrying."
        ) from exc

    except Exception as exc:
        raise HindsightRetentionError(
            "Hindsight retention outcome is uncertain. "
            "Investigate the interaction document before retrying."
        ) from exc

    if getattr(response, "success", None) is not True:
        raise HindsightRetentionError(
            "Hindsight did not confirm successful synchronous retention."
        )

    if getattr(response, "bank_id", None) != bank_id:
        raise HindsightRetentionError(
            "Hindsight returned an unexpected bank ID."
        )

    if getattr(response, "var_async", None) is not False:
        raise HindsightRetentionError(
            "Hindsight did not confirm synchronous execution."
        )

    items_count = getattr(response, "items_count", None)

    if (
        not isinstance(items_count, int)
        or isinstance(items_count, bool)
        or items_count != len(items)
    ):
        raise HindsightRetentionError(
            "Hindsight did not confirm the expected number "
            "of retained items."
        )

    return {
        "accepted": True,
        "completed": True,
        "bank_id": bank_id,
        "interaction_id": str(interaction_id),
        "operation_id": operation_id,
        "document_id": document_id,
        "submitted_evidence_count": len(items),
        "retained_evidence_count": items_count,
        "status": "completed",
        "provider_async": False,
        "idempotency_strategy": "stable_document_id_upsert",
    }

