
from getpass import getpass

from sqlalchemy import text

from backend.app.core.database import engine
from backend.app.core.security import hash_password


def main():
    email = input("User email: ").strip().lower()
    password = getpass("New password: ")
    confirmation = getpass("Confirm new password: ")

    if password != confirmation:
        raise ValueError("Passwords do not match.")

    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")

    password_digest = hash_password(password)

    with engine.begin() as connection:
        result = connection.execute(
            text("""
                UPDATE users
                SET password_hash = :password_hash
                WHERE email = :email
            """),
            {
                "password_hash": password_digest,
                "email": email,
            },
        )

        if result.rowcount != 1:
            raise RuntimeError(
                "Expected exactly one user to be updated."
            )

    print("Password updated successfully.")


if __name__ == "__main__":
    main()
