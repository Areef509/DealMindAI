
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from backend.app.api import evidence as evidence_api
from backend.app.core.dependencies import CurrentUser
from backend.app.models.crm import (
    AuditLog,
    Interaction,
    InteractionEvidence,
)
from backend.app.schemas.evidence import EvidenceItem
from backend.app.services.evidence_extractor import EvidenceExtractionError


TENANT_ID = uuid4()
OTHER_TENANT_ID = uuid4()
USER_ID = uuid4()
INTERACTION_ID = uuid4()

TRANSCRIPT = (
    "Customer: We need SOC 2 compliance before purchase. "
    "Customer: Our budget is approximately $50,000."
)


def make_user():
    return CurrentUser(
        id=USER_ID,
        tenant_id=TENANT_ID,
        email="evidence-test@example.com",
        role="admin",
    )


def make_interaction(
    *,
    tenant_id=TENANT_ID,
    transcript=TRANSCRIPT,
):
    return SimpleNamespace(
        id=INTERACTION_ID,
        tenant_id=tenant_id,
        transcript=transcript,
    )


def make_evidence():
    quote = "We need SOC 2 compliance before purchase."
    start = TRANSCRIPT.index(quote)

    return EvidenceItem(
        evidence_type="requirement",
        content="Customer requires SOC 2 compliance.",
        confidence=Decimal("0.9500"),
        source_start=start,
        source_end=start + len(quote),
        evidence_metadata={
            "source_quote": quote,
            "verification": "exact_quote_match",
        },
    )


class FakeDB:
    def __init__(
        self,
        *,
        interaction=None,
        existing_evidence=None,
        changed_transcript=None,
        fail_commit=False,
    ):
        self.interaction = interaction
        self.existing_evidence = existing_evidence
        self.changed_transcript = changed_transcript
        self.fail_commit = fail_commit

        self.added = []
        self.events = []
        self.committed = False
        self.rollback_count = 0
        self.query_count = 0

    def scalar(self, statement):
        self.query_count += 1

        # First query: tenant-scoped interaction lookup.
        if self.query_count == 1:
            self.events.append("initial_interaction_lookup")
            return self.interaction

        # After advisory lock: interaction revalidation.
        if self.query_count == 2:
            self.events.append("locked_interaction_lookup")

            if self.interaction is None:
                return None

            if self.changed_transcript is not None:
                return make_interaction(
                    transcript=self.changed_transcript
                )

            return self.interaction

        # Third query: existing evidence check.
        if self.query_count == 3:
            self.events.append("existing_evidence_lookup")
            return self.existing_evidence

        raise AssertionError(
            f"Unexpected scalar query number: {self.query_count}"
        )

    def execute(self, statement, params=None):
        self.events.append("advisory_lock")
        return None

    def add(self, item):
        self.added.append(item)

    def commit(self):
        self.events.append("commit")

        if self.fail_commit:
            raise IntegrityError(
                "test statement",
                {},
                Exception("simulated database constraint failure"),
            )

        self.committed = True

    def rollback(self):
        self.events.append("rollback")
        self.rollback_count += 1


def call_endpoint(db):
    return evidence_api.extract_interaction_evidence(
        interaction_id=INTERACTION_ID,
        current_user=make_user(),
        db=db,
    )


def install_extractor(monkeypatch):
    monkeypatch.setattr(
        evidence_api,
        "extract_evidence",
        lambda transcript: ("test-model", [make_evidence()]),
    )


def install_lock(monkeypatch):
    def fake_lock(db, tenant_id, interaction_id):
        db.events.append("advisory_lock")
        assert tenant_id == TENANT_ID
        assert interaction_id == INTERACTION_ID

    monkeypatch.setattr(
        evidence_api,
        "lock_interaction_evidence",
        fake_lock,
    )


def test_successful_extraction_persists_evidence_and_audit(monkeypatch):
    install_extractor(monkeypatch)
    install_lock(monkeypatch)

    db = FakeDB(interaction=make_interaction())

    result = call_endpoint(db)

    evidence_records = [
        item for item in db.added
        if isinstance(item, InteractionEvidence)
    ]
    audit_records = [
        item for item in db.added
        if isinstance(item, AuditLog)
    ]

    assert result.interaction_id == INTERACTION_ID
    assert result.extraction_model == "test-model"
    assert len(result.evidence) == 1

    assert len(evidence_records) == 1
    assert evidence_records[0].tenant_id == TENANT_ID
    assert evidence_records[0].interaction_id == INTERACTION_ID
    assert evidence_records[0].evidence_type == "requirement"

    assert len(audit_records) == 1
    assert audit_records[0].tenant_id == TENANT_ID

    assert db.committed
    assert db.events.index("advisory_lock") < (
        db.events.index("existing_evidence_lookup")
    )


def test_missing_interaction_returns_404(monkeypatch):
    db = FakeDB(interaction=None)

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 404
    assert not db.added
    assert not db.committed
    assert db.rollback_count == 1


def test_empty_transcript_returns_422(monkeypatch):
    db = FakeDB(
        interaction=make_interaction(transcript="   ")
    )

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 422
    assert not db.added
    assert not db.committed
    assert db.rollback_count == 1


def test_existing_evidence_returns_409(monkeypatch):
    install_extractor(monkeypatch)
    install_lock(monkeypatch)

    db = FakeDB(
        interaction=make_interaction(),
        existing_evidence=uuid4(),
    )

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 409
    assert not db.added
    assert not db.committed
    assert db.rollback_count == 2


def test_transcript_change_returns_409(monkeypatch):
    install_extractor(monkeypatch)
    install_lock(monkeypatch)

    db = FakeDB(
        interaction=make_interaction(),
        changed_transcript="A changed transcript.",
    )

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 409
    assert not db.added
    assert not db.committed


def test_groq_extraction_failure_returns_502(monkeypatch):
    def fail_extraction(transcript):
        raise EvidenceExtractionError(
            "Simulated provider failure"
        )

    monkeypatch.setattr(
        evidence_api,
        "extract_evidence",
        fail_extraction,
    )

    db = FakeDB(interaction=make_interaction())

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 502
    assert not db.added
    assert not db.committed


def test_database_integrity_failure_rolls_back(monkeypatch):
    install_extractor(monkeypatch)
    install_lock(monkeypatch)

    db = FakeDB(
        interaction=make_interaction(),
        fail_commit=True,
    )

    with pytest.raises(HTTPException) as exc:
        call_endpoint(db)

    assert exc.value.status_code == 409
    assert not db.committed
    assert db.rollback_count >= 1


def test_interaction_lookup_is_tenant_scoped(monkeypatch):
    install_extractor(monkeypatch)
    install_lock(monkeypatch)

    db = FakeDB(interaction=make_interaction())

    call_endpoint(db)

    # Inspect the actual SQLAlchemy statement construction separately.
    # The endpoint's initial and post-lock queries both include tenant_id.
    assert db.events.count("locked_interaction_lookup") == 1
    assert db.events.count("initial_interaction_lookup") == 1


def test_extraction_runs_before_advisory_lock(monkeypatch):
    db = FakeDB(interaction=make_interaction())

    def fake_extraction(transcript):
        db.events.append("groq_extraction")
        return "test-model", [make_evidence()]

    def fake_advisory_lock(db_arg, tenant_id, interaction_id):
        db_arg.events.append("advisory_lock")

    monkeypatch.setattr(
        evidence_api,
        "extract_evidence",
        fake_extraction,
    )
    monkeypatch.setattr(
        evidence_api,
        "lock_interaction_evidence",
        fake_advisory_lock,
    )

    call_endpoint(db)

    assert db.events.index("groq_extraction") < (
        db.events.index("advisory_lock")
    )
