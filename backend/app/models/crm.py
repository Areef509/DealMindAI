
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_membership_tenant_user"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(30), default="member", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_accounts_tenant_id"),
        UniqueConstraint("tenant_id", "name", name="uq_accounts_tenant_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(120))
    website: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "account_id"],
            ["accounts.tenant_id", "accounts.id"],
            ondelete="CASCADE",
            name="fk_contacts_tenant_account",
        ),
        Index("ix_contacts_tenant_account", "tenant_id", "account_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    job_title: Mapped[str | None] = mapped_column(String(150))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_opportunities_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "account_id"],
            ["accounts.tenant_id", "accounts.id"],
            ondelete="RESTRICT",
            name="fk_opportunities_tenant_account",
        ),
        Index("ix_opportunities_tenant_stage", "tenant_id", "stage"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )

    learning_origin: Mapped[str] = mapped_column(
    String(10),
    nullable=False,
    default="real",
    server_default="real",
)
    account_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(250), nullable=False)
    stage: Mapped[str] = mapped_column(String(50), default="discovery", nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    expected_close_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )




class Interaction(Base):
    __tablename__ = "interactions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_interactions_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"],
            ["opportunities.tenant_id", "opportunities.id"],
            ondelete="CASCADE",
            name="fk_interactions_tenant_opportunity",
        ),
        Index("ix_interactions_tenant_opportunity", "tenant_id", "opportunity_id"),
        Index("ix_interactions_tenant_occurred", "tenant_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    interaction_type: Mapped[str] = mapped_column(String(40), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    source_reference: Mapped[str | None] = mapped_column(String(500))
    transcript: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )



class InteractionEvidence(Base):
    __tablename__ = "interaction_evidence"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "interaction_id"],
            ["interactions.tenant_id", "interactions.id"],
            ondelete="CASCADE",
            name="fk_evidence_tenant_interaction",
        ),
        Index(
            "ix_evidence_tenant_interaction",
            "tenant_id",
            "interaction_id",
        ),
        CheckConstraint(
            """
            (
                source_start IS NULL
                AND source_end IS NULL
            )
            OR
            (
                source_start IS NOT NULL
                AND source_end IS NOT NULL
                AND source_start >= 0
                AND source_end > source_start
            )
            """,
            name="ck_evidence_valid_source_range",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_evidence_valid_confidence",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )

    interaction_id: Mapped[uuid.UUID] = mapped_column(nullable=False)

    evidence_type: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    source_start: Mapped[int | None] = mapped_column(Integer)

    source_end: Mapped[int | None] = mapped_column(Integer)

    confidence: Mapped[float | None] = mapped_column()

    evidence_metadata: Mapped[dict | None] = mapped_column(
        "metadata",
        JSON,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )



class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            [
                "tenant_memberships.tenant_id",
                "tenant_memberships.user_id",
            ],
            name="fk_audit_tenant_actor_membership",
            ondelete="SET NULL (actor_user_id)",
        ),
        Index("ix_audit_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class HindsightMemorySync(Base):
    __tablename__ = "hindsight_memory_syncs"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"],
            ["opportunities.tenant_id", "opportunities.id"],
            ondelete="CASCADE",
            name="fk_hindsight_sync_tenant_opportunity",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "interaction_id"],
            ["interactions.tenant_id", "interactions.id"],
            ondelete="CASCADE",
            name="fk_hindsight_sync_tenant_interaction",
        ),
        UniqueConstraint(
            "tenant_id",
            "interaction_id",
            name="uq_hindsight_sync_tenant_interaction",
        ),
        UniqueConstraint(
            "operation_id",
            name="uq_hindsight_sync_operation",
        ),
        Index(
            "ix_hindsight_sync_tenant_status",
            "tenant_id",
            "status",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed', 'cancelled')",
            name="ck_hindsight_sync_valid_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_hindsight_sync_nonnegative_attempts",
        ),
        CheckConstraint(
            "submitted_evidence_count >= 0",
            name="ck_hindsight_sync_nonnegative_submitted_count",
        ),
        CheckConstraint(
            "retained_evidence_count IS NULL OR retained_evidence_count >= 0",
            name="ck_hindsight_sync_nonnegative_evidence_count",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    interaction_id: Mapped[uuid.UUID] = mapped_column(nullable=False)

    bank_id: Mapped[str] = mapped_column(String(120), nullable=False)
    operation_id: Mapped[str] = mapped_column(String(200), nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    submitted_evidence_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    retained_evidence_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(Text)
    synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )




class DealOutcome(Base):
    __tablename__ = "deal_outcomes"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "opportunity_id"],
            ["opportunities.tenant_id", "opportunities.id"],
            ondelete="CASCADE",
            name="fk_deal_outcome_tenant_opportunity",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_interaction_id"],
            ["interactions.tenant_id", "interactions.id"],
            ondelete="RESTRICT",
            name="fk_deal_outcome_tenant_interaction",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "recorded_by"],
            ["tenant_memberships.tenant_id", "tenant_memberships.user_id"],
            ondelete="RESTRICT",
            name="fk_deal_outcome_tenant_recorder",
        ),
        UniqueConstraint(
            "tenant_id",
            "opportunity_id",
            name="uq_deal_outcome_tenant_opportunity",
        ),
        UniqueConstraint(
            "tenant_id",
            "id",
            name="uq_deal_outcome_tenant_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "source_type",
            "source_dataset",
            "source_record_id",
            name="uq_deal_outcome_source_record",
        ),
        CheckConstraint(
            "outcome IN ('won', 'lost', 'stalled')",
            name="ck_deal_outcome_valid_outcome",
        ),
        CheckConstraint(
            "origin IN ('real', 'synthetic')",
            name="ck_deal_outcome_valid_origin",
        ),
        CheckConstraint(
            "source_type IN ('manual', 'historical_import')",
            name="ck_deal_outcome_valid_source_type",
        ),
        CheckConstraint(
            """
            (
                source_type = 'manual'
                AND source_dataset IS NULL
                AND source_record_id IS NULL
            )
            OR
            (
                source_type = 'historical_import'
                AND source_dataset IS NOT NULL
                AND source_record_id IS NOT NULL
            )
            """,
            name="ck_deal_outcome_source_provenance",
        ),
        CheckConstraint(
            """
            (
                reason IS NULL
                AND rationale_verification = 'not_provided'
            )
            OR
            (
                reason IS NOT NULL
                AND rationale_verification = 'user_reported_unverified'
            )
            """,
            name="ck_deal_outcome_rationale_verification",
        ),
        Index(
            "ix_deal_outcomes_tenant_origin_outcome",
            "tenant_id",
            "origin",
            "outcome",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )

    source_interaction_id: Mapped[uuid.UUID | None] = mapped_column(
        nullable=True,
    )

    recorded_by: Mapped[uuid.UUID] = mapped_column(
        nullable=False,
    )

    outcome: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    origin: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    rationale_verification: Mapped[str] = mapped_column(
        String(40),
        default="user_reported_unverified",
        server_default="user_reported_unverified",
        nullable=False,
    )

    source_type: Mapped[str] = mapped_column(
        String(30),
        default="manual",
        server_default="manual",
        nullable=False,
    )

    source_dataset: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    source_record_id: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    outcome_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )





class DealOutcomeMemorySync(Base):
    __tablename__ = "deal_outcome_memory_syncs"

    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "outcome_id"],
            ["deal_outcomes.tenant_id", "deal_outcomes.id"],
            ondelete="CASCADE",
            name="fk_outcome_memory_sync_tenant_outcome",
        ),
        UniqueConstraint(
            "tenant_id",
            "outcome_id",
            name="uq_outcome_memory_sync_tenant_outcome",
        ),
        UniqueConstraint(
            "operation_id",
            name="uq_outcome_memory_sync_operation",
        ),
        Index(
            "ix_outcome_memory_sync_tenant_status",
            "tenant_id",
            "status",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed', 'cancelled')",
            name="ck_outcome_memory_sync_valid_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_attempts",
        ),
        CheckConstraint(
            "submitted_memory_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_submitted",
        ),
        CheckConstraint(
            "retained_memory_count IS NULL OR retained_memory_count >= 0",
            name="ck_outcome_memory_sync_nonnegative_retained",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )

    outcome_id: Mapped[uuid.UUID] = mapped_column(nullable=False)

    bank_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    operation_id: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    submitted_memory_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    retained_memory_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(Text)

    synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

