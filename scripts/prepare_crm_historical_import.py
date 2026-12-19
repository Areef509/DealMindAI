
import csv
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text

from backend.app.core.database import SessionLocal
from backend.app.models.crm import Account, Opportunity

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "Nouramoh-CRM"
TENANT_ID = "c55ca7ed-5345-4b88-9c18-74521fe3185b"
DATASET = "nouramoh-crm-sales-pipeline"

def read_csv(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def source_uuid(prefix, value):
    return uuid5(NAMESPACE_URL, f"dealmind:{DATASET}:{prefix}:{value}")

def source_datetime(value):
    parsed = date.fromisoformat(value.strip())
    return datetime.combine(parsed, time.min, tzinfo=timezone.utc)

accounts = read_csv("accounts.csv")
pipeline = read_csv("sales_pipeline.csv")

closed = [
    r for r in pipeline
    if r["deal_stage"].strip().lower() in {"won", "lost"}
]

assert len(accounts) == 85, f"Expected 85 accounts, got {len(accounts)}"
assert len(closed) == 6711, f"Expected 6711 closed deals, got {len(closed)}"

account_ids = {}
created_accounts = 0
created_opportunities = 0
import_rows = []

with SessionLocal() as db:
    with db.begin():
        db.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": TENANT_ID},
        )

        existing_accounts = db.execute(
            select(Account).where(Account.tenant_id == TENANT_ID)
        ).scalars().all()

        account_map = {a.name: a for a in existing_accounts}

        for row in accounts:
            name = row["account"].strip()
            if name not in account_map:
                account = Account(
                    id=source_uuid("account", name),
                    tenant_id=TENANT_ID,
                    name=name,
                    industry=row["sector"].strip() or None,
                )
                db.add(account)
                account_map[name] = account
                created_accounts += 1

        db.flush()

        for row in closed:
            source_id = row["opportunity_id"].strip()
            account_name = row["account"].strip()
            account = account_map[account_name]

            outcome = row["deal_stage"].strip().lower()
            stage = "closed_won" if outcome == "won" else "closed_lost"

            opportunity_id = source_uuid("opportunity", source_id)
            amount = Decimal(row["close_value"].strip())

            name = (
                f"{account_name} | {row['product'].strip()} | "
                f"{row['sales_agent'].strip()} | CRM-{source_id}"
            )

            if len(name) > 250:
                raise ValueError(f"Opportunity name too long: {source_id}")

            existing = db.get(Opportunity, opportunity_id)

            if existing:
                if (
                    str(existing.tenant_id) != TENANT_ID
                    or existing.learning_origin != "synthetic"
                    or existing.account_id != account.id
                    or existing.stage != stage
                ):
                    raise ValueError(
                        f"Existing opportunity conflicts with source {source_id}"
                    )
            else:
                opportunity = Opportunity(
                    id=opportunity_id,
                    tenant_id=TENANT_ID,
                    learning_origin="synthetic",
                    account_id=account.id,
                    name=name,
                    stage=stage,
                    amount=amount,
                    currency="USD",
                    created_at=source_datetime(row["engage_date"]),
                )
                db.add(opportunity)
                created_opportunities += 1

            import_rows.append({
                "opportunity_id": str(opportunity_id),
                "source_record_id": source_id,
                "outcome": outcome,
                "origin": "synthetic",
                "outcome_at": source_datetime(row["close_date"]).isoformat(),
            })

        db.flush()

output = DATA / "deal_outcomes_import.csv"
with output.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=[
            "opportunity_id",
            "source_record_id",
            "outcome",
            "origin",
            "outcome_at",
        ],
    )
    writer.writeheader()
    writer.writerows(import_rows)

print("Preparation completed.")
print("New accounts:", created_accounts)
print("New opportunities:", created_opportunities)
print("Historical outcome rows:", len(import_rows))
print("Import CSV:", output)
