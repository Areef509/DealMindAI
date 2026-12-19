
from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from hindsight_client_api.exceptions import ApiException

from backend.app.core.database import get_db
from backend.app.core.dependencies import CurrentUser, get_current_user
from backend.app.models.crm import (
    HindsightMemorySync,
    Interaction,
    InteractionEvidence,
    Opportunity,
)
from backend.app.schemas.memory_reflect import (
    EvidenceValidationSummary,
    MemoryReflectRequest,
    MemoryReflectResponse,
    ReflectedCrossDealEvidence,
    ReflectedDirective,
    ReflectedMemory,
    ReflectedMentalModel,
    ReflectionUsage,
)
from backend.app.services.cross_deal_learning import (
    retrieve_cross_deal_evidence,
)
from backend.app.services.hindsight_memory import (
    HindsightConfigurationError,
    build_opportunity_bank_id,
    get_hindsight_client,
)


logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/opportunities",
    tags=["Hindsight Memory"],
)

MAX_REFLECTION_TOKENS = 2500
MAX_RECALL_TOKENS = 2048
MAX_SOURCE_FACT_TOKENS = 2048
MAX_CATALOGUE_ITEMS = 30
MAX_CATALOGUE_TEXT_LENGTH = 1200
MAX_QUOTES_PER_ITEM = 5

EVIDENCE_GROUPS = (
    "verified_requirements",
    "decision_timeline",
    "outstanding_commitments",
    "risks_and_objections",
    "recommended_next_actions",
)


SALES_INTELLIGENCE_SCHEMA = {
    "type": "object",
    "properties": {
        "executive_summary": {
            "type": "string",
        },
        "verified_requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "requirement": {"type": "string"},
                    "claim_type": {
                        "type": "string",
                        "enum": ["verified_fact", "inference"],
                    },
                    "supporting_evidence_quotes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "requirement",
                    "claim_type",
                    "supporting_evidence_quotes",
                ],
                "additionalProperties": False,
            },
        },
        "decision_timeline": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "milestone": {"type": "string"},
                    "claim_type": {
                        "type": "string",
                        "enum": ["verified_fact", "inference"],
                    },
                    "supporting_evidence_quotes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "milestone",
                    "claim_type",
                    "supporting_evidence_quotes",
                ],
                "additionalProperties": False,
            },
        },
        "outstanding_commitments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "commitment": {"type": "string"},
                    "due_or_trigger": {"type": "string"},
                    "claim_type": {
                        "type": "string",
                        "enum": ["verified_fact", "inference"],
                    },
                    "supporting_evidence_quotes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "owner",
                    "commitment",
                    "due_or_trigger",
                    "claim_type",
                    "supporting_evidence_quotes",
                ],
                "additionalProperties": False,
            },
        },
        "risks_and_objections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "risk": {"type": "string"},
                    "business_impact": {"type": "string"},
                    "claim_type": {
                        "type": "string",
                        "enum": ["verified_fact", "inference"],
                    },
                    "supporting_evidence_quotes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "risk",
                    "business_impact",
                    "claim_type",
                    "supporting_evidence_quotes",
                ],
                "additionalProperties": False,
            },
        },
        "recommended_next_actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {"type": "string"},
                    "rationale": {"type": "string"},
                    "priority": {
                        "type": "string",
                        "enum": ["high", "medium", "low"],
                    },
                    "claim_type": {
                        "type": "string",
                        "enum": ["recommendation"],
                    },
                    "supporting_evidence_quotes": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "required": [
                    "action",
                    "rationale",
                    "priority",
                    "claim_type",
                    "supporting_evidence_quotes",
                ],
                "additionalProperties": False,
            },
        },
        "uncertainties": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": [
        "executive_summary",
        "verified_requirements",
        "decision_timeline",
        "outstanding_commitments",
        "risks_and_objections",
        "recommended_next_actions",
        "uncertainties",
    ],
    "additionalProperties": False,
}


def set_tenant_context(db: Session, tenant_id: UUID) -> None:
    db.execute(
        text(
            "SELECT set_config("
            "'app.current_tenant_id', :tenant_id, true)"
        ),
        {"tenant_id": str(tenant_id)},
    )


def normalize_memory(item) -> ReflectedMemory:
    return ReflectedMemory(
        id=item.id,
        text=item.text,
        type=item.type,
        context=item.context,
        occurred_start=item.occurred_start,
        occurred_end=item.occurred_end,
        mentioned_at=item.mentioned_at,
        document_id=item.document_id,
        chunk_id=item.chunk_id,
        tags=item.tags,
        metadata=item.metadata,
    )


def normalize_usage(usage) -> ReflectionUsage | None:
    if usage is None:
        return None

    return ReflectionUsage(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        total_tokens=usage.total_tokens,
        cached_tokens=usage.cached_tokens,
        thoughts_tokens=usage.thoughts_tokens,
    )


def _metadata_value(metadata, key: str):
    if isinstance(metadata, dict):
        return metadata.get(key)

    if metadata is not None:
        return getattr(metadata, key, None)

    return None


def is_verified_source_fact(item) -> bool:
    return (
        _metadata_value(item.metadata, "verification")
        == "exact_quote_match"
    )


def build_current_evidence_catalogue(
    recall_response,
) -> tuple[
    list[ReflectedMemory],
    list[ReflectedMemory],
    str,
]:
    source_fact_values = (
        list(recall_response.source_facts.values())
        if recall_response.source_facts
        else []
    )

    recall_results = list(recall_response.results or [])

    # Source facts are considered first so contextual observations
    # cannot consume the entire catalogue before source facts appear.
    candidates = source_fact_values + recall_results

    catalogue: list[ReflectedMemory] = []
    verified_source_facts: list[ReflectedMemory] = []
    seen_ids: set[str] = set()

    for item in candidates:
        if not item.id or not item.text:
            continue

        memory_id = str(item.id)

        if memory_id in seen_ids:
            continue

        seen_ids.add(memory_id)

        memory = normalize_memory(item)
        catalogue.append(memory)

        if is_verified_source_fact(item):
            verified_source_facts.append(memory)

        if len(catalogue) >= MAX_CATALOGUE_ITEMS:
            break

    verified_ids = {
        str(memory.id)
        for memory in verified_source_facts
        if memory.id
    }

    catalogue_lines = []

    for memory in catalogue:
        memory_id = str(memory.id)

        if memory_id in verified_ids:
            evidence_status = (
                "CANDIDATE_VERIFIED_SOURCE_FACT - "
                "PostgreSQL verification still required"
            )
        else:
            evidence_status = (
                "UNVERIFIED_CONTEXT_ONLY - "
                "cannot independently establish claims"
            )

        catalogue_lines.append(
            f"MEMORY_ID: {memory_id}\n"
            f"MEMORY_TYPE: {memory.type or 'unknown'}\n"
            f"EVIDENCE_STATUS: {evidence_status}\n"
            f"EVIDENCE: {memory.text[:MAX_CATALOGUE_TEXT_LENGTH]}"
        )

    catalogue_context = (
        "\n\n".join(catalogue_lines)
        if catalogue_lines
        else "No current-opportunity memory records were retrieved."
    )

    return catalogue, verified_source_facts, catalogue_context


def _normalize_quote_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def load_verified_evidence_sources(
    db: Session,
    tenant_id: UUID,
    opportunity_id: UUID,
    verified_source_facts: list[ReflectedMemory],
) -> dict[str, str]:
    """
    Map Hindsight source-fact IDs to original transcript quotations.

    A source fact is accepted only when:
    - Its evidence ID is a valid UUID.
    - The evidence belongs to the authenticated tenant.
    - Its interaction belongs to the requested opportunity.
    - Its verification metadata is exact_quote_match.
    - Its stored source offsets point to the exact quotation.
    """
    memory_to_evidence: dict[str, UUID] = {}

    for memory in verified_source_facts:
        if not memory.id:
            continue

        evidence_id = _metadata_value(
            memory.metadata,
            "evidence_id",
        )

        if not evidence_id:
            continue

        try:
            parsed_evidence_id = UUID(str(evidence_id))
        except (ValueError, TypeError, AttributeError):
            continue

        memory_to_evidence[str(memory.id)] = parsed_evidence_id

    if not memory_to_evidence:
        return {}

    rows = db.execute(
        select(InteractionEvidence, Interaction)
        .join(
            Interaction,
            (
                InteractionEvidence.interaction_id == Interaction.id
            )
            & (
                InteractionEvidence.tenant_id == Interaction.tenant_id
            ),
        )
        .where(
            InteractionEvidence.tenant_id == tenant_id,
            InteractionEvidence.id.in_(
                set(memory_to_evidence.values())
            ),
            Interaction.tenant_id == tenant_id,
            Interaction.opportunity_id == opportunity_id,
        )
    ).all()

    verified_quotes_by_evidence_id: dict[UUID, str] = {}

    for evidence, interaction in rows:
        metadata = evidence.evidence_metadata or {}

        if not isinstance(metadata, dict):
            continue

        if metadata.get("verification") != "exact_quote_match":
            continue

        source_quote = metadata.get("source_quote")
        transcript = interaction.transcript

        if (
            not isinstance(source_quote, str)
            or not source_quote.strip()
            or not isinstance(transcript, str)
        ):
            continue

        source_start = evidence.source_start
        source_end = evidence.source_end

        if source_start is None or source_end is None:
            continue

        if (
            source_start < 0
            or source_end <= source_start
            or source_end > len(transcript)
        ):
            continue

        if transcript[source_start:source_end] != source_quote:
            continue

        verified_quotes_by_evidence_id[evidence.id] = source_quote

    memory_to_quote: dict[str, str] = {}

    for memory_id, evidence_id in memory_to_evidence.items():
        quote = verified_quotes_by_evidence_id.get(evidence_id)

        if quote:
            memory_to_quote[memory_id] = quote

    return memory_to_quote


def resolve_evidence_quote(
    quote: str,
    verified_quotes_by_memory_id: dict[str, str],
) -> list[str]:
    """
    Require complete quotation equality after whitespace and
    case normalization.

    Partial quotations and paraphrases are rejected.
    """
    normalized_quote = _normalize_quote_text(quote)

    if not normalized_quote:
        return []

    matched_ids = []

    for memory_id, source_quote in verified_quotes_by_memory_id.items():
        normalized_source = _normalize_quote_text(source_quote)

        if normalized_quote == normalized_source:
            matched_ids.append(memory_id)

    return matched_ids


def _classify_claim_support(
    group_name: str,
    claim_type: str,
    resolved_ids: list[str],
) -> str:
    """
    Classify source verification separately from claim verification.

    Exact quotation matching cannot prove semantic entailment.
    """
    if group_name == "recommended_next_actions":
        return (
            "recommendation_with_source"
            if resolved_ids
            else "recommendation_without_source"
        )

    if claim_type == "inference":
        return (
            "inference_with_verified_source_quotes"
            if resolved_ids
            else "unverified_inference"
        )

    if resolved_ids:
        return "source_quote_verified_claim_review_required"

    return "unsupported_no_verified_quote"


def _normalize_commitment_owner(
    owner,
    canonical_quotes: list[str],
) -> str:
    """
    First-person wording does not establish speaker identity.

    Speaker identity must come from independently verified
    interaction speaker metadata. This endpoint does not currently
    establish that identity, so the owner remains unspecified.
    """
    return "Unspecified speaker"


def build_safe_executive_summary(
    structured_output: dict | None,
) -> str:
    """
    Build the executive summary from backend-validated source
    quotations only.

    A valid quotation does not establish that the model's claim
    interpretation is correct.
    """
    if not isinstance(structured_output, dict):
        return "No validated source quotations are available."

    verified_quotes: list[str] = []
    seen: set[str] = set()

    for group_name in (
        "verified_requirements",
        "decision_timeline",
        "outstanding_commitments",
        "risks_and_objections",
        "recommended_next_actions",
    ):
        items = structured_output.get(group_name, [])

        if not isinstance(items, list):
            continue

        for item in items:
            if not isinstance(item, dict):
                continue

            quotes = item.get("supporting_evidence_quotes", [])

            if not isinstance(quotes, list):
                continue

            for quote in quotes:
                if not isinstance(quote, str) or not quote.strip():
                    continue

                normalized = _normalize_quote_text(quote)

                if normalized in seen:
                    continue

                seen.add(normalized)
                verified_quotes.append(quote)

    if not verified_quotes:
        return "No validated source quotations are available."

    lines = [
        "Source Evidence Summary",
        (
            "The following are complete quotations matched against "
            "the original interaction transcripts. They establish "
            "source wording only. They do not independently verify "
            "the interpretation, speaker identity, or business "
            "conclusions drawn from them."
        ),
    ]

    for quote in verified_quotes:
        lines.append(f'- "{quote}"')

    return "\n".join(lines)


def resolve_structured_evidence(
    structured_output: dict | None,
    verified_quotes_by_memory_id: dict[str, str],
) -> tuple[dict | None, EvidenceValidationSummary]:
    output = (
        deepcopy(structured_output)
        if isinstance(structured_output, dict)
        else None
    )

    reference_count = 0
    valid_reference_count = 0
    invalid_reference_count = 0

    # An item without a valid matched quotation is counted as
    # lacking verified evidence, even if it submitted an invalid quote.
    items_without_evidence = 0
    items_with_invalid_evidence = 0

    if output is not None:
        for group_name in EVIDENCE_GROUPS:
            group = output.get(group_name, [])

            if not isinstance(group, list):
                output[group_name] = []
                continue

            for item in group:
                if not isinstance(item, dict):
                    continue

                raw_quotes = item.get(
                    "supporting_evidence_quotes",
                    [],
                )

                if not isinstance(raw_quotes, list):
                    raw_quotes = []

                quotes = list(
                    dict.fromkeys(
                        quote.strip()
                        for quote in raw_quotes
                        if isinstance(quote, str) and quote.strip()
                    )
                )[:MAX_QUOTES_PER_ITEM]

                resolved_ids: list[str] = []
                canonical_quotes: list[str] = []
                invalid_quotes: list[str] = []

                for quote in quotes:
                    matched_ids = resolve_evidence_quote(
                        quote,
                        verified_quotes_by_memory_id,
                    )

                    reference_count += 1

                    if not matched_ids:
                        invalid_quotes.append(quote)
                        invalid_reference_count += 1
                        continue

                    valid_reference_count += 1

                    for memory_id in matched_ids:
                        if memory_id not in resolved_ids:
                            resolved_ids.append(memory_id)

                        original_quote = (
                            verified_quotes_by_memory_id[memory_id]
                        )

                        if original_quote not in canonical_quotes:
                            canonical_quotes.append(original_quote)

                if not resolved_ids:
                    items_without_evidence += 1

                if invalid_quotes:
                    items_with_invalid_evidence += 1

                if invalid_quotes and resolved_ids:
                    validation_status = "partially_validated"
                elif invalid_quotes:
                    validation_status = "invalid"
                elif resolved_ids:
                    validation_status = "references_valid"
                else:
                    validation_status = "no_evidence"

                # Only original PostgreSQL-verified quotations
                # survive into the returned structured output.
                item["supporting_evidence_quotes"] = canonical_quotes
                item["supporting_memory_ids"] = resolved_ids

                claim_type = item.get("claim_type", "")

                support_status = _classify_claim_support(
                    group_name,
                    claim_type,
                    resolved_ids,
                )

                # A valid quote does not prove the semantic correctness
                # of a model-generated claim. Never return the model's
                # "verified_fact" label as an independently verified fact.
                if (
                    group_name != "recommended_next_actions"
                    and claim_type == "verified_fact"
                ):
                    if resolved_ids:
                        item["claim_type"] = "claim_requiring_review"
                    else:
                        item["claim_type"] = "inference"

                item["claim_support_status"] = support_status

                if group_name == "outstanding_commitments":
                    item["owner"] = _normalize_commitment_owner(
                        item.get("owner"),
                        canonical_quotes,
                    )

                    # Do not infer a commitment deadline from a
                    # separate timeline statement.
                    item["due_or_trigger"] = ""

                if group_name == "recommended_next_actions":
                    item["rationale_status"] = (
                        "AI-generated rationale; "
                        "not independently verified"
                    )
                    item["priority_status"] = (
                        "AI-assigned priority; "
                        "not independently verified"
                    )

                item["evidence_validation"] = {
                    "status": validation_status,
                    "valid_memory_ids": resolved_ids,
                    "matched_evidence_quotes": canonical_quotes,
                    "invalid_evidence_quotes": invalid_quotes,
                }

                item["evidence_sources"] = {
                    "opportunity_memory_ids": resolved_ids,
                    "cross_deal_memory_ids": [],
                }

        output["executive_summary"] = build_safe_executive_summary(
            output
        )

        uncertainties = output.get("uncertainties", [])

        if not isinstance(uncertainties, list):
            output["uncertainties"] = []
        else:
            output["uncertainties"] = [
                value.strip()
                for value in uncertainties
                if isinstance(value, str) and value.strip()
            ]

    summary = EvidenceValidationSummary(
        reference_count=reference_count,
        valid_reference_count=valid_reference_count,
        invalid_reference_count=invalid_reference_count,
        items_without_evidence=items_without_evidence,
        items_with_invalid_evidence=items_with_invalid_evidence,
    )

    return output, summary


def build_evidence_grounded_reflection(
    structured_output: dict | None,
) -> str:
    """
    Render only backend-validated structured output.

    The renderer never uses raw Hindsight free-form prose.
    """
    if not isinstance(structured_output, dict):
        return (
            "Structured reflection was unavailable. "
            "No claims are presented as verified."
        )

    lines: list[str] = []

    status_labels = {
        "source_quote_verified_claim_review_required": (
            "Source quotation verified against PostgreSQL; "
            "claim interpretation requires review and is not "
            "independently semantically verified"
        ),
        "inference_with_verified_source_quotes": (
            "Inference linked to verified source quotations; "
            "not an established fact"
        ),
        "unverified_inference": (
            "Unverified inference; not an established fact"
        ),
        "unsupported_no_verified_quote": (
            "Unsupported by a verified source quotation"
        ),
        "recommendation_with_source": (
            "AI recommendation linked to a verified source quotation; "
            "the recommendation and its rationale are not independently "
            "verified"
        ),
        "recommendation_without_source": (
            "AI recommendation without a matched source quotation"
        ),
    }

    summary = structured_output.get("executive_summary")

    if isinstance(summary, str) and summary.strip():
        lines.extend([
            "## Executive Summary",
            summary.strip(),
            (
                "Quotation verification establishes source-text "
                "existence, not the correctness of an interpretation."
            ),
        ])

    groups = (
        ("verified_requirements", "Requirements", "requirement"),
        ("decision_timeline", "Decision Timeline", "milestone"),
        (
            "outstanding_commitments",
            "Outstanding Commitments",
            "commitment",
        ),
        ("risks_and_objections", "Risks and Objections", "risk"),
        (
            "recommended_next_actions",
            "Recommended Next Actions",
            "action",
        ),
    )

    for group_name, heading, primary_field in groups:
        items = structured_output.get(group_name) or []

        if not isinstance(items, list) or not items:
            continue

        lines.extend(["", f"## {heading}"])

        for item in items:
            if not isinstance(item, dict):
                continue

            claim = item.get(primary_field)

            if not isinstance(claim, str) or not claim.strip():
                continue

            lines.append(f"- **{claim.strip()}**")

            if group_name == "outstanding_commitments":
                owner = item.get("owner")

                if owner:
                    lines.append(f"  Owner: {owner}")

                due_or_trigger = item.get("due_or_trigger")

                if due_or_trigger:
                    lines.append(
                        f"  Due or trigger: {due_or_trigger}"
                    )

            elif group_name == "risks_and_objections":
                impact = item.get("business_impact")

                if impact:
                    lines.append(f"  Potential impact: {impact}")

            elif group_name == "recommended_next_actions":
                rationale = item.get("rationale")
                priority = item.get("priority")

                if rationale:
                    lines.append(f"  AI-generated rationale: {rationale}")

                if priority:
                    lines.append(
                        f"  AI-assigned priority: {priority}"
                    )

                rationale_status = item.get("rationale_status")

                if rationale_status:
                    lines.append(
                        f"  Rationale status: {rationale_status}"
                    )

            quotes = item.get("supporting_evidence_quotes") or []

            if quotes:
                lines.append("  Matched source quotations:")

                for quote in quotes:
                    lines.append(f'  - "{quote}"')
            else:
                lines.append("  Matched source quotations: None.")

            support_status = item.get("claim_support_status")

            label = status_labels.get(
                support_status,
                "Evidence status not established",
            )

            lines.append(f"  Evidence status: {label}.")

    uncertainties = structured_output.get("uncertainties") or []

    if isinstance(uncertainties, list) and uncertainties:
        lines.extend([
            "",
            "## Uncertainties",
            "AI-identified open questions; not established facts.",
        ])

        for uncertainty in uncertainties:
            if isinstance(uncertainty, str) and uncertainty.strip():
                lines.append(f"- {uncertainty.strip()}")

    lines.extend([
        "",
        "---",
        (
            "Evidence policy: displayed source quotations have been "
            "matched against original PostgreSQL interaction transcripts. "
            "Quotation matching establishes source-text existence, "
            "not the semantic correctness of a claim or the identity "
            "of the speaker. Recommendations, rationales, and priorities "
            "are AI-generated proposals. Historical outcomes establish "
            "recorded outcomes, not causality."
        ),
    ])

    return "\n".join(lines).strip()


def sanitize_returned_memories(
    memories: list[ReflectedMemory],
    verified_quotes_by_memory_id: dict[str, str],
) -> list[ReflectedMemory]:
    """
    Prevent generated Hindsight memory descriptions from presenting
    inferred speaker identities or interpretations as transcript facts.

    Only memories mapped to original PostgreSQL-verified transcript
    quotations retain the verified-evidence tag.

    All other memories are explicitly labelled as unverified context,
    and any inherited verified-evidence tag is removed.
    """
    sanitized: list[ReflectedMemory] = []

    for memory in memories:
        memory_id = str(memory.id) if memory.id else None
        tags = list(memory.tags or [])

        if memory_id and memory_id in verified_quotes_by_memory_id:
            safe_text = verified_quotes_by_memory_id[memory_id]
            safe_context = (
                "Original quotation verified against the PostgreSQL "
                "interaction transcript. The quotation does not "
                "independently establish speaker identity or "
                "semantic interpretation."
            )

            safe_tags = [
                tag for tag in tags
                if tag != "unverified-context"
            ]

            if "verified-evidence" not in safe_tags:
                safe_tags.append("verified-evidence")

        else:
            original_text = memory.text or ""
            prefix = "Unverified Hindsight context:"

            if original_text.startswith(prefix):
                safe_text = original_text
            else:
                safe_text = f"{prefix} {original_text}"

            safe_context = (
                "Contextual memory only. Not independently verified "
                "against an original interaction transcript. "
                "Must not be treated as an established fact."
            )

            safe_tags = [
                tag for tag in tags
                if tag != "verified-evidence"
            ]

            if "unverified-context" not in safe_tags:
                safe_tags.append("unverified-context")

        sanitized.append(
            ReflectedMemory(
                id=memory.id,
                text=safe_text,
                type=memory.type,
                context=safe_context,
                occurred_start=memory.occurred_start,
                occurred_end=memory.occurred_end,
                mentioned_at=memory.mentioned_at,
                document_id=memory.document_id,
                chunk_id=memory.chunk_id,
                tags=safe_tags,
                metadata=memory.metadata,
            )
        )

    return sanitized


def sanitize_mental_models(
    mental_models: list[ReflectedMentalModel],
) -> list[ReflectedMentalModel]:
    """
    Mental models are generated Hindsight interpretations.
    They are not PostgreSQL-verified transcript evidence.
    """
    sanitized = []

    for item in mental_models:
        context = item.context or ""

        sanitized.append(
            ReflectedMentalModel(
                id=item.id,
                text=item.text,
                context=(
                    "Unverified generated mental model. "
                    "Not independently validated against original "
                    "interaction transcripts. "
                    f"{context}"
                ).strip(),
            )
        )

    return sanitized


def sanitize_directives(
    directives: list[ReflectedDirective],
) -> list[ReflectedDirective]:
    """
    Directives are generated guidance, not verified customer facts.
    """
    sanitized = []

    for item in directives:
        content = item.content or ""

        sanitized.append(
            ReflectedDirective(
                id=item.id,
                name=item.name,
                content=(
                    "Unverified generated guidance; "
                    "not an established customer commitment or fact. "
                    f"{content}"
                ).strip(),
            )
        )

    return sanitized


def merge_reflected_memories(
    recalled_memories: list[ReflectedMemory],
    reflected_memories: list[ReflectedMemory],
) -> list[ReflectedMemory]:
    merged: list[ReflectedMemory] = []
    seen_ids: set[str] = set()

    for memory in recalled_memories + reflected_memories:
        memory_id = str(memory.id) if memory.id else None

        if memory_id and memory_id in seen_ids:
            continue

        if memory_id:
            seen_ids.add(memory_id)

        merged.append(memory)

    return merged


def build_reflection_context(
    current_catalogue: str,
    historical_context: str,
    verified_quotes_by_memory_id: dict[str, str],
) -> str:
    verified_quote_lines = []

    for memory_id, source_quote in verified_quotes_by_memory_id.items():
        verified_quote_lines.append(
            f"MEMORY_ID: {memory_id}\n"
            f"ORIGINAL_VERIFIED_QUOTE: {source_quote}"
        )

    original_quote_context = (
        "\n\n".join(verified_quote_lines)
        if verified_quote_lines
        else "No original verified quotations were available."
    )

    return (
        "You are DealMind, an evidence-grounded B2B sales intelligence "
        "agent. Analyze the opportunity using the supplied evidence.\n\n"
        "CURRENT OPPORTUNITY MEMORY CATALOGUE:\n"
        f"{current_catalogue}\n\n"
        "ORIGINAL VERIFIED INTERACTION QUOTATIONS:\n"
        f"{original_quote_context}\n\n"
        "CROSS-DEAL HISTORICAL OUTCOME EVIDENCE:\n"
        f"{historical_context}\n\n"
        "STRICT EVIDENCE AND BUSINESS RULES:\n"
        "1. Never invent memory UUIDs.\n"
        "2. Only ORIGINAL_VERIFIED_QUOTE entries are valid "
        "supporting quotations.\n"
        "3. Copy each supporting quotation completely and verbatim.\n"
        "4. Partial quotations and paraphrases are not acceptable.\n"
        "5. Never put generated explanations, inferences, risks, "
        "recommendations, or summaries inside supporting quotes.\n"
        "6. A quote match proves source-text existence only. "
        "It does not prove that a claim is semantically supported.\n"
        "7. Do not assume a claim is a verified fact merely because "
        "a related quotation exists.\n"
        "8. A verified requirement must be directly established by "
        "the original quotation.\n"
        "9. A commitment must describe only what the source actually says.\n"
        "10. Do not assign a speaker or role unless source evidence "
        "explicitly identifies that speaker.\n"
        "11. First-person wording such as 'we' does not establish "
        "the speaker's identity.\n"
        "12. Do not infer a commitment deadline from a separate "
        "decision-timeline statement.\n"
        "13. Put decision dates and milestones in decision_timeline.\n"
        "14. A security review is not proof of veto power.\n"
        "15. A risk inferred from facts must be labelled inference.\n"
        "16. For recommendations, cite motivating original evidence, "
        "not the recommendation itself.\n"
        "17. A recommendation's rationale and priority are AI-generated "
        "judgments, not verified customer statements.\n"
        "18. If no original quotation supports a claim, use an empty "
        "supporting_evidence_quotes array.\n"
        "19. Do not cite IDs, timestamps, labels, or descriptions as quotes.\n"
        "20. Use current-opportunity evidence for current claims.\n"
        "21. Historical outcomes establish recorded outcome and date "
        "only, not the cause of the outcome.\n"
        "22. User-reported historical rationales are unverified.\n"
        "23. Never infer causation from one historical outcome.\n"
        "24. Do not invent requirements, commitments, objections, "
        "deadlines, or customer statements.\n"
        "25. Distinguish verified source quotations, claim interpretations, "
        "inferences, and recommendations.\n"
        "26. Do not turn an SSO documentation commitment into an "
        "RBAC documentation commitment without explicit evidence.\n"
        "27. Do not use historical evidence as a current customer quote.\n"
        "28. Context-only Hindsight memories are not authoritative "
        "source evidence.\n"
        "29. Never infer a speaker identity from generated Hindsight "
        "observations.\n"
        "30. The executive_summary field is not authoritative. "
        "The backend will construct the returned summary from "
        "validated source quotations.\n"
    )


@router.post(
    "/{opportunity_id}/memory-reflect",
    response_model=MemoryReflectResponse,
)
async def reflect_on_opportunity(
    opportunity_id: UUID,
    payload: MemoryReflectRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MemoryReflectResponse:

    tenant_id = current_user.tenant_id
    query = payload.query.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Reflection query cannot be empty.",
        )

    # 1. Establish authenticated tenant context.
    set_tenant_context(db, tenant_id)

    # 2. Verify opportunity ownership and learning origin.
    opportunity = db.execute(
        select(Opportunity).where(
            Opportunity.id == opportunity_id,
            Opportunity.tenant_id == tenant_id,
        )
    ).scalar_one_or_none()

    if opportunity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found.",
        )

    learning_origin = opportunity.learning_origin

    if learning_origin not in {"real", "synthetic"}:
        logger.error(
            "invalid_opportunity_learning_origin",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Opportunity learning classification is invalid.",
        )

    # 3. Require confirmed Hindsight retention.
    completed_sync = db.execute(
        select(HindsightMemorySync.id)
        .where(
            HindsightMemorySync.tenant_id == tenant_id,
            HindsightMemorySync.opportunity_id == opportunity_id,
            HindsightMemorySync.status == "completed",
        )
        .limit(1)
    ).scalar_one_or_none()

    if completed_sync is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No completed Hindsight memory sync exists "
                "for this opportunity."
            ),
        )

    # 4. Retrieve origin-scoped historical evidence.
    try:
        cross_deal_result = await retrieve_cross_deal_evidence(
            db=db,
            tenant_id=tenant_id,
            opportunity_id=opportunity_id,
            origin=learning_origin,
            query=query,
        )

    except HindsightConfigurationError:
        logger.exception(
            "cross_deal_reflection_configuration_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hindsight memory service is not configured.",
        )

    except ApiException:
        logger.exception(
            "cross_deal_reflection_provider_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Historical deal evidence retrieval failed.",
        )

    except Exception:
        logger.exception(
            "cross_deal_reflection_retrieval_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve historical deal evidence.",
        )

    cross_deal_evidence = [
        ReflectedCrossDealEvidence(
            outcome_id=item.outcome_id,
            memory_id=item.memory_id,
            outcome=item.outcome,
            outcome_at=item.outcome_at,
            rationale_verification=item.rationale_verification,
            proof_count=item.proof_count,
        )
        for item in cross_deal_result.evidence
    ]

    cross_deal_memory_ids = {
        str(item.memory_id)
        for item in cross_deal_evidence
        if item.memory_id
    }

    # 5. Provide only safe historical outcome metadata.
    historical_context_lines = []

    for item in cross_deal_evidence:
        outcome_at = item.outcome_at

        if isinstance(outcome_at, datetime):
            outcome_date = outcome_at.isoformat()
        else:
            outcome_date = str(outcome_at)

        historical_context_lines.append(
            f"MEMORY_ID: {item.memory_id}\n"
            f"OUTCOME: {item.outcome}\n"
            f"OUTCOME_DATE: {outcome_date}\n"
            f"RATIONALE_VERIFICATION: "
            f"{item.rationale_verification}\n"
            "LIMITATION: This establishes the recorded outcome "
            "and date only, not the cause of the outcome."
        )

    historical_context = (
        "\n\n".join(historical_context_lines)
        if historical_context_lines
        else "No eligible historical deal outcome evidence was retrieved."
    )

    # 6. Derive opportunity bank internally.
    bank_id = build_opportunity_bank_id(
        tenant_id,
        opportunity.id,
    )

    # 7. Initialize Hindsight client.
    try:
        client = get_hindsight_client()

    except HindsightConfigurationError:
        logger.exception(
            "hindsight_reflect_configuration_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hindsight memory service is not configured.",
        )

    try:
        # 8. Recall current-opportunity memories and source facts.
        recall_response = await client.arecall(
            bank_id=bank_id,
            query=query,
            max_tokens=MAX_RECALL_TOKENS,
            budget="mid",
            trace=False,
            include_source_facts=True,
            max_source_facts_tokens=MAX_SOURCE_FACT_TOKENS,
        )

        (
            recalled_memories,
            verified_source_facts,
            current_evidence_catalogue,
        ) = build_current_evidence_catalogue(recall_response)

        opportunity_memory_ids = {
            str(memory.id)
            for memory in recalled_memories
            if memory.id
        }

        verified_source_fact_ids = {
            str(memory.id)
            for memory in verified_source_facts
            if memory.id
        }

        # 9. Verify original quotations against PostgreSQL.
        verified_quotes_by_memory_id = load_verified_evidence_sources(
            db=db,
            tenant_id=tenant_id,
            opportunity_id=opportunity_id,
            verified_source_facts=verified_source_facts,
        )

        logger.info(
            "hindsight_reflection_evidence_catalogue_built",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
            recalled_memory_count=len(recalled_memories),
            current_memory_id_count=len(opportunity_memory_ids),
            verified_source_fact_count=len(verified_source_facts),
            verified_source_fact_id_count=len(verified_source_fact_ids),
            original_verified_quote_count=len(
                verified_quotes_by_memory_id
            ),
            cross_deal_memory_id_count=len(cross_deal_memory_ids),
            source_facts_truncated=(
                recall_response.source_facts_truncated is True
            ),
        )

        # 10. Build constrained reflection context.
        reflection_context = build_reflection_context(
            current_evidence_catalogue,
            historical_context,
            verified_quotes_by_memory_id,
        )

        # 11. Generate structured reflection.
        response = await client.areflect(
            bank_id=bank_id,
            query=query,
            context=reflection_context,
            budget="mid",
            max_tokens=MAX_REFLECTION_TOKENS,
            response_schema=deepcopy(SALES_INTELLIGENCE_SCHEMA),
            include_facts=True,
        )

        based_on = response.based_on

        reflected_memories = (
            [
                normalize_memory(item)
                for item in (based_on.memories or [])
            ]
            if based_on
            else []
        )

        memories = merge_reflected_memories(
            recalled_memories,
            reflected_memories,
        )

        # Only original PostgreSQL-verified quotations are returned
        # as verified source text. Other memories are context only.
        memories = sanitize_returned_memories(
            memories,
            verified_quotes_by_memory_id,
        )

        raw_mental_models = (
            [
                ReflectedMentalModel(
                    id=item.id,
                    text=item.text,
                    context=item.context,
                )
                for item in (based_on.mental_models or [])
            ]
            if based_on
            else []
        )

        mental_models = sanitize_mental_models(
            raw_mental_models
        )

        raw_directives = (
            [
                ReflectedDirective(
                    id=item.id,
                    name=item.name,
                    content=item.content,
                )
                for item in (based_on.directives or [])
            ]
            if based_on
            else []
        )

        directives = sanitize_directives(raw_directives)

        # 12. Validate structured evidence.
        validated_output, evidence_validation = (
            resolve_structured_evidence(
                response.structured_output,
                verified_quotes_by_memory_id,
            )
        )

        # 13. Render the user-facing reflection only from
        # backend-validated structured output.
        grounded_reflection = build_evidence_grounded_reflection(
            validated_output
        )

        logger.info(
            "hindsight_opportunity_reflected",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
            learning_origin=learning_origin,
            memory_count=len(memories),
            recalled_memory_count=len(recalled_memories),
            verified_source_fact_count=len(verified_source_facts),
            original_verified_quote_count=len(
                verified_quotes_by_memory_id
            ),
            mental_model_count=len(mental_models),
            directive_count=len(directives),
            cross_deal_eligible_outcome_count=(
                cross_deal_result.eligible_outcome_count
            ),
            cross_deal_retrieved_evidence_count=(
                cross_deal_result.retrieved_evidence_count
            ),
            cross_deal_matched_observation_count=(
                cross_deal_result.matched_observation_count
            ),
            evidence_reference_count=(
                evidence_validation.reference_count
            ),
            valid_evidence_reference_count=(
                evidence_validation.valid_reference_count
            ),
            invalid_evidence_reference_count=(
                evidence_validation.invalid_reference_count
            ),
            items_without_verified_evidence=(
                evidence_validation.items_without_evidence
            ),
            items_with_invalid_evidence=(
                evidence_validation.items_with_invalid_evidence
            ),
            structured_output_available=(
                validated_output is not None
            ),
        )

        return MemoryReflectResponse(
            opportunity_id=opportunity_id,
            query=query,
            reflection=grounded_reflection,
            structured_output=validated_output,
            structured_output_error=response.structured_output_error,
            memory_count=len(memories),
            memories=memories,
            mental_model_count=len(mental_models),
            mental_models=mental_models,
            directive_count=len(directives),
            directives=directives,
            evidence_validation=evidence_validation,
            usage=normalize_usage(response.usage),
            learning_origin=learning_origin,
            cross_deal_eligible_outcome_count=(
                cross_deal_result.eligible_outcome_count
            ),
            cross_deal_retrieved_evidence_count=(
                cross_deal_result.retrieved_evidence_count
            ),
            cross_deal_matched_observation_count=(
                cross_deal_result.matched_observation_count
            ),
            cross_deal_source_facts_truncated=(
                cross_deal_result.source_facts_truncated
            ),
            cross_deal_evidence=cross_deal_evidence,
        )

    except ApiException:
        logger.exception(
            "hindsight_opportunity_reflect_provider_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Hindsight could not complete the opportunity reflection."
            ),
        )

    except HTTPException:
        raise

    except Exception:
        logger.exception(
            "hindsight_opportunity_reflect_failed",
            tenant_id=str(tenant_id),
            opportunity_id=str(opportunity_id),
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to analyze opportunity memory.",
        )

    finally:
        try:
            await client.aclose()
        except Exception:
            logger.warning(
                "hindsight_reflect_client_close_failed",
                opportunity_id=str(opportunity_id),
            )
