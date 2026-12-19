
"""add tenant row level security

Revision ID: cdaba0d8df0d
Revises: cad08f251029
"""

from typing import Sequence, Union

from alembic import op

revision: str = "cdaba0d8df0d"
down_revision: Union[str, Sequence[str], None] = "cad08f251029"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TENANT_TABLES = (
    "accounts",
    "contacts",
    "opportunities",
    "interactions",
    "interaction_evidence",
)


def upgrade() -> None:
    # Tenant-owned business tables.
    for table in TENANT_TABLES:
        op.execute(f"""
            ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {table} FORCE ROW LEVEL SECURITY;

            CREATE POLICY {table}_tenant_isolation
            ON {table}
            FOR ALL
            TO dealmind_runtime
            USING (
                tenant_id =
                NULLIF(
                    current_setting('app.current_tenant_id', true),
                    ''
                )::uuid
            )
            WITH CHECK (
                tenant_id =
                NULLIF(
                    current_setting('app.current_tenant_id', true),
                    ''
                )::uuid
            );
        """)

    # Tenants: runtime can read only the active tenant.
    op.execute("""
        ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenants FORCE ROW LEVEL SECURITY;

        CREATE POLICY tenants_tenant_read
        ON tenants
        FOR SELECT
        TO dealmind_runtime
        USING (
            id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        );
    """)

    # Memberships: runtime can read memberships for the active tenant.
    op.execute("""
        ALTER TABLE tenant_memberships ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenant_memberships FORCE ROW LEVEL SECURITY;

        CREATE POLICY memberships_tenant_read
        ON tenant_memberships
        FOR SELECT
        TO dealmind_runtime
        USING (
            tenant_id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        );
    """)

    # Users: visible only when they belong to the active tenant.
    op.execute("""
        ALTER TABLE users ENABLE ROW LEVEL SECURITY;
        ALTER TABLE users FORCE ROW LEVEL SECURITY;

        CREATE POLICY users_tenant_read
        ON users
        FOR SELECT
        TO dealmind_runtime
        USING (
            EXISTS (
                SELECT 1
                FROM tenant_memberships AS tm
                WHERE tm.user_id = users.id
                  AND tm.tenant_id =
                    NULLIF(
                        current_setting('app.current_tenant_id', true),
                        ''
                    )::uuid
            )
        );
    """)

    # Audit logs: tenant-scoped reading and append-only insertion.
    op.execute("""
        ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
        ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

        CREATE POLICY audit_logs_tenant_read
        ON audit_logs
        FOR SELECT
        TO dealmind_runtime
        USING (
            tenant_id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        );

        CREATE POLICY audit_logs_tenant_insert
        ON audit_logs
        FOR INSERT
        TO dealmind_runtime
        WITH CHECK (
            tenant_id =
            NULLIF(
                current_setting('app.current_tenant_id', true),
                ''
            )::uuid
        );
    """)

    # Restrict sensitive identity and tenant administration tables.
    op.execute("""
        REVOKE INSERT, UPDATE, DELETE
        ON tenants, users, tenant_memberships
        FROM dealmind_runtime;

        GRANT SELECT
        ON tenants, users, tenant_memberships
        TO dealmind_runtime;
    """)


def downgrade() -> None:
    # Remove policies and disable RLS on application tables.
    tables = (
        *TENANT_TABLES,
        "tenants",
        "tenant_memberships",
        "users",
        "audit_logs",
    )

    policy_names = {
        "accounts": ["accounts_tenant_isolation"],
        "contacts": ["contacts_tenant_isolation"],
        "opportunities": ["opportunities_tenant_isolation"],
        "interactions": ["interactions_tenant_isolation"],
        "interaction_evidence": [
            "interaction_evidence_tenant_isolation"
        ],
        "tenants": ["tenants_tenant_read"],
        "tenant_memberships": ["memberships_tenant_read"],
        "users": ["users_tenant_read"],
        "audit_logs": [
            "audit_logs_tenant_read",
            "audit_logs_tenant_insert",
        ],
    }

    for table in tables:
        for policy in policy_names[table]:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON {table};")

        op.execute(f"""
            ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
            ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
        """)

    # Restore the earlier runtime CRUD grants on identity tables.
    op.execute("""
        GRANT SELECT, INSERT, UPDATE, DELETE
        ON tenants, users, tenant_memberships
        TO dealmind_runtime;
    """)
