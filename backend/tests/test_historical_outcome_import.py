
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from backend.app.api.historical_outcome_import import (
    import_historical_outcomes,
    parse_timestamp,
)
from backend.app.core.dependencies import CurrentUser
from backend.app.models.crm import AuditLog, DealOutcome, Opportunity

TENANT_ID = uuid4()
USER_ID = uuid4()
OPPORTUNITY_ID = uuid4()
INTERACTION_ID = uuid4()


def make_user():
    return CurrentUser(
        id=USER_ID,
        tenant_id=TENANT_ID,
        email="test@example.com",
        role="admin",
    )


def make_csv(
    *,
    opportunity_id=None,
    outcome="won",
    origin="synthetic",
    interaction_id="",
):
    return (
        "opportunity_id,source_record_id,outcome,origin,"
        "outcome_at,source_interaction_id,reason\n"
        f"{opportunity_id or OPPORTUNITY_ID},TEST-001,"
        f"{outcome},{origin},2026-12-19T10:00:00+05:30,"
        f"{interaction_id},Synthetic test reason for validation.\n"
    )


class FakeResult:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeDB:
    def __init__(
        self,
        *,
        opportunities=None,
        interactions=None,
        existing_outcomes=None,
        fail_flush=False,
    ):
        self.opportunities = opportunities or []
        self.interactions = interactions or []
        self.existing_outcomes = existing_outcomes or []
        self.fail_flush = fail_flush
        self.added = []
        self.committed = False
        self.rolled_back = False

    def scalars(self, statement):
        entity = statement.column_descriptions[0]["entity"]

        if entity is Opportunity:
            return FakeResult(self.opportunities)

        if entity is DealOutcome:
            return FakeResult(self.existing_outcomes)

        raise AssertionError(f"Unexpected query entity: {entity}")

    def scalar(self, statement):
        return self.interactions[0] if self.interactions else None

    def add(self, item):
        self.added.append(item)

    def flush(self):
        if self.fail_flush:
            raise IntegrityError(
                "test statement",
                {},
                Exception("simulated constraint failure"),
            )

        for item in self.added:
            if isinstance(item, (DealOutcome, AuditLog)) and item.id is None:
                item.id = uuid4()

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


def make_opportunity():
    return SimpleNamespace(
        id=OPPORTUNITY_ID,
        learning_origin="synthetic",
    )


def call_import(db, csv_content=None, **overrides):
    params = {
        "csv_content": csv_content or make_csv(),
        "source_dataset": "pytest-dataset",
        "rights_confirmed": True,
        "rights_basis": "Internally generated synthetic test data",
        "current_user": make_user(),
        "db": db,
    }
    params.update(overrides)
    return import_historical_outcomes(**params)


def test_valid_import_creates_outcome_and_audit():
    db = FakeDB(opportunities=[make_opportunity()])

    result = call_import(db)

    assert result["status"] == "imported"
    assert result["imported_count"] == 1
    assert result["outcomes"][0]["outcome"] == "won"
    assert result["outcomes"][0]["origin"] == "synthetic"
    assert result["outcomes"][0]["rationale_verification"] == (
        "user_reported_unverified"
    )
    assert sum(isinstance(x, DealOutcome) for x in db.added) == 1
    assert sum(isinstance(x, AuditLog) for x in db.added) == 1
    assert db.committed
    assert not db.rolled_back


def test_missing_rights_attestation_is_rejected():
    db = FakeDB()

    with pytest.raises(HTTPException) as exc:
        call_import(db, rights_confirmed=False)

    assert exc.value.status_code == 422
    assert not db.committed
    assert not db.added
    # Rights validation happens before the endpoint's transaction block.
    assert not db.rolled_back


def test_unsupported_outcome_is_rejected():
    db = FakeDB()

    with pytest.raises(HTTPException) as exc:
        call_import(db, make_csv(outcome="pending"))

    assert exc.value.status_code == 422
    assert not db.added
    assert db.rolled_back


def test_cross_tenant_or_missing_opportunity_is_rejected():
    db = FakeDB(opportunities=[])

    with pytest.raises(HTTPException) as exc:
        call_import(db)

    assert exc.value.status_code == 422
    assert not db.added
    assert not db.committed
    assert db.rolled_back


def test_existing_outcome_is_rejected():
    db = FakeDB(
        opportunities=[make_opportunity()],
        existing_outcomes=[SimpleNamespace(id=uuid4())],
    )

    with pytest.raises(HTTPException) as exc:
        call_import(db)

    assert exc.value.status_code == 409
    assert not db.added
    assert not db.committed
    assert db.rolled_back


def test_wrong_source_interaction_is_rejected():
    db = FakeDB(opportunities=[make_opportunity()])

    with pytest.raises(HTTPException) as exc:
        call_import(
            db,
            make_csv(interaction_id=str(INTERACTION_ID)),
        )

    assert exc.value.status_code == 422
    assert not db.added
    assert not db.committed
    assert db.rolled_back


def test_database_integrity_failure_rolls_back():
    db = FakeDB(
        opportunities=[make_opportunity()],
        fail_flush=True,
    )

    with pytest.raises(HTTPException) as exc:
        call_import(db)

    assert exc.value.status_code == 409
    assert not db.committed
    assert db.rolled_back


def test_timestamp_requires_timezone():
    with pytest.raises(HTTPException) as exc:
        parse_timestamp("2026-12-19T10:00:00", 2)

    assert exc.value.status_code == 422
