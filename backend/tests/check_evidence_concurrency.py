
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from backend.app.api import evidence as evidence_api
from backend.app.core.database import RuntimeSessionLocal, SessionLocal
from backend.app.core.dependencies import CurrentUser
from backend.app.models.crm import (
    Account,
    AuditLog,
    Interaction,
    InteractionEvidence,
    Opportunity,
    TenantMembership,
)
from backend.app.schemas.evidence import EvidenceItem


TRANSCRIPT = (
    "Customer: We need SOC 2 compliance before purchase. "
    "Customer: Our budget is approximately $50,000."
)


def main():
    if RuntimeSessionLocal is None:
        raise RuntimeError("DATABASE_RUNTIME_URL is not configured.")

    account_id = None
    opportunity_id = None
    interaction_id = None
    tenant_id = None
    original_extractor = evidence_api.extract_evidence

    try:
        # Use an existing tenant membership as the test actor.
        # No user or membership is created.
        with SessionLocal() as admin:
            membership = admin.scalar(
                select(TenantMembership).limit(1)
            )

            if membership is None:
                raise RuntimeError(
                    "No tenant membership is available for the test."
                )

            tenant_id = membership.tenant_id
            user = CurrentUser(
                id=membership.user_id,
                tenant_id=tenant_id,
                email="concurrency-test@local.invalid",
                role=membership.role,
            )

            evidence_api.set_tenant_context(admin, tenant_id)

            account = Account(
                tenant_id=tenant_id,
                name=f"Evidence Concurrency Test {uuid4().hex}",
                industry="Integration Test",
            )
            admin.add(account)
            admin.flush()
            account_id = account.id

            opportunity = Opportunity(
                tenant_id=tenant_id,
                account_id=account_id,
                name=f"Evidence Concurrency Opportunity {uuid4().hex}",
                stage="discovery",
                currency="USD",
                learning_origin="real",
            )
            admin.add(opportunity)
            admin.flush()
            opportunity_id = opportunity.id

            interaction = Interaction(
                tenant_id=tenant_id,
                opportunity_id=opportunity_id,
                interaction_type="call",
                occurred_at=datetime.now(timezone.utc),
                transcript=TRANSCRIPT,
                source_reference="concurrency-integration-test",
            )
            admin.add(interaction)
            admin.flush()
            interaction_id = interaction.id
            admin.commit()

        quote = "We need SOC 2 compliance before purchase."
        start = TRANSCRIPT.index(quote)

        barrier = Barrier(2)

        def controlled_extract(transcript):
            if transcript != TRANSCRIPT:
                raise AssertionError("Unexpected transcript supplied.")

            # Force both requests to finish extraction before either
            # can proceed to the database persistence phase.
            barrier.wait(timeout=20)

            item = EvidenceItem(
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
            return "integration-test-model", [item]

        evidence_api.extract_evidence = controlled_extract

        def invoke_endpoint():
            db = RuntimeSessionLocal()
            try:
                # Simulate the transaction-local tenant context normally
                # established by the authentication dependency.
                evidence_api.set_tenant_context(db, tenant_id)

                result = evidence_api.extract_interaction_evidence(
                    interaction_id=interaction_id,
                    current_user=user,
                    db=db,
                )
                return ("success", result)

            except HTTPException as exc:
                return ("http_error", exc.status_code)

            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(invoke_endpoint),
                executor.submit(invoke_endpoint),
            ]
            outcomes = [future.result(timeout=40) for future in futures]

        statuses = sorted(
            outcome[1] if outcome[0] == "http_error" else 200
            for outcome in outcomes
        )

        print("Concurrent request statuses:", statuses)

        if statuses != [200, 409]:
            raise AssertionError(
                f"Expected one 200 and one 409; received {statuses}"
            )

        with SessionLocal() as admin:
            evidence_api.set_tenant_context(admin, tenant_id)

            evidence_count = admin.scalar(
                select(func.count())
                .select_from(InteractionEvidence)
                .where(
                    InteractionEvidence.tenant_id == tenant_id,
                    InteractionEvidence.interaction_id == interaction_id,
                )
            )

            audit_count = admin.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.tenant_id == tenant_id,
                    AuditLog.action == "interaction.evidence_extracted",
                    AuditLog.resource_type == "interaction",
                    AuditLog.resource_id == str(interaction_id),
                )
            )

            print("Persisted evidence rows:", evidence_count)
            print("Persisted audit rows:", audit_count)

            if evidence_count != 1:
                raise AssertionError(
                    f"Expected exactly one evidence row; got {evidence_count}"
                )

            if audit_count != 1:
                raise AssertionError(
                    f"Expected exactly one audit row; got {audit_count}"
                )

        print("PASS: concurrent evidence persistence is serialized.")

    finally:
        evidence_api.extract_evidence = original_extractor

        # Delete only records created by this test.
        if tenant_id is not None:
            with SessionLocal() as admin:
                evidence_api.set_tenant_context(admin, tenant_id)

                if interaction_id is not None:
                    admin.execute(
                        delete(AuditLog).where(
                            AuditLog.tenant_id == tenant_id,
                            AuditLog.action == "interaction.evidence_extracted",
                            AuditLog.resource_type == "interaction",
                            AuditLog.resource_id == str(interaction_id),
                        )
                    )

                    admin.execute(
                        delete(Interaction).where(
                            Interaction.tenant_id == tenant_id,
                            Interaction.id == interaction_id,
                        )
                    )

                if opportunity_id is not None:
                    admin.execute(
                        delete(Opportunity).where(
                            Opportunity.tenant_id == tenant_id,
                            Opportunity.id == opportunity_id,
                        )
                    )

                if account_id is not None:
                    admin.execute(
                        delete(Account).where(
                            Account.tenant_id == tenant_id,
                            Account.id == account_id,
                        )
                    )

                admin.commit()

        print("Test cleanup completed for its temporary records.")


if __name__ == "__main__":
    main()
