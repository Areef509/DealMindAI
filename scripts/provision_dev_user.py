
from getpass import getpass
from uuid import uuid4

from sqlalchemy import text

from backend.app.core.database import engine
from backend.app.core.security import hash_password


def main():
    email = input("Test user email: ").strip().lower()

    if not email or "@" not in email:
        raise ValueError("Enter a valid email address.")

    password = getpass("Set test password: ")
    confirmation = getpass("Confirm test password: ")

    if password != confirmation:
        raise ValueError("Passwords do not match.")

    if len(password) < 12:
        raise ValueError("Use a password with at least 12 characters.")

    tenant_id = uuid4()
    user_id = uuid4()
    membership_id = uuid4()
    password_digest = hash_password(password)

    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO tenants
                    (id, name, slug, is_active, created_at)
                VALUES
                    (:id, :name, :slug, TRUE, NOW())
            """),
            {
                "id": tenant_id,
                "name": "DealMind Local Test",
                "slug": "dealmind-local-test",
            },
        )

        connection.execute(
            text("""
                INSERT INTO users
                    (id, email, password_hash, is_active, created_at)
                VALUES
                    (:id, :email, :password_hash, TRUE, NOW())
            """),
            {
                "id": user_id,
                "email": email,
                "password_hash": password_digest,
            },
        )

        connection.execute(
            text("""
                INSERT INTO tenant_memberships
                    (id, tenant_id, user_id, role, created_at)
                VALUES
                    (:id, :tenant_id, :user_id, :role, NOW())
            """),
            {
                "id": membership_id,
                "tenant_id": tenant_id,
                "user_id": user_id,
                "role": "admin",
            },
        )

    print("\nTest account provisioned successfully.")
    print("Tenant ID:", tenant_id)
    print("User ID:", user_id)
    print("Email:", email)
    print("Role: admin")
    print("\nKeep the Tenant ID for the login test.")


if __name__ == "__main__":
    main()
