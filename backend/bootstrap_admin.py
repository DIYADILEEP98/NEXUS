"""NEXUS - One-time administrator provisioning."""

from getpass import getpass
from uuid import uuid4

from dotenv import dotenv_values
from pydantic import ValidationError
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import BASE_DIR
from app.core.passwords import PasswordPolicyError, password_service
from app.schemas.auth import UserRegister


def main():
    config = dotenv_values(BASE_DIR / ".env")

    if not config.get("POSTGRES_PASSWORD"):
        raise SystemExit("Administrator database credentials missing.")

    host = config.get("POSTGRES_HOST", "127.0.0.1")

    if host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Local database required.")

    print("\nNEXUS ADMINISTRATOR SETUP")

    name = input("Full name: ").strip()
    email = input("Email address: ").strip()

    password = getpass("Administrator password: ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    try:
        registration = UserRegister(
            full_name=name,
            email=email,
            password=password,
        )

        hashed = password_service.hash_password(
            registration.password.get_secret_value()
        )

    except ValidationError as exc:
        for error in exc.errors(
            include_input=False,
            include_context=False,
        ):
            print("Field:", error["loc"])
            print("Reason:", error["msg"])

        raise SystemExit("Registration validation failed.") from None

    except PasswordPolicyError as exc:
        raise SystemExit(str(exc)) from None

    url = URL.create(
        drivername="postgresql+pg8000",
        username=config.get("POSTGRES_USER", "nexus_admin"),
        password=config["POSTGRES_PASSWORD"],
        host=host,
        port=int(config.get("POSTGRES_PORT", "5432")),
        database=config.get("POSTGRES_DB", "nexus_db"),
    )

    engine = create_engine(
        url,
        echo=False,
        hide_parameters=True,
        connect_args={"timeout": 10},
    )

    try:
        with engine.begin() as connection:
            connection.execute(text("SET LOCAL lock_timeout = '5s'"))

            connection.execute(
                text("LOCK TABLE nexus.users IN SHARE ROW EXCLUSIVE MODE")
            )

            existing_admin = connection.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM nexus.users
                    WHERE role = 'admin'
                """)
            )

            if existing_admin:
                raise SystemExit("Administrator already exists. No changes made.")

            existing_email = connection.scalar(
                text("""
                    SELECT EXISTS (
                        SELECT 1 FROM nexus.users
                        WHERE lower(btrim(email)) = :email
                    )
                """),
                {"email": str(registration.email)},
            )

            if existing_email:
                raise SystemExit("Email already registered. No changes made.")

            admin_id = uuid4()

            connection.execute(
                text("""
                    INSERT INTO nexus.users (
                        id,
                        email,
                        full_name,
                        password_hash,
                        role,
                        department,
                        is_active,
                        is_verified,
                        failed_login_attempts,
                        token_version
                    )
                    VALUES (
                        :id,
                        :email,
                        :full_name,
                        :password_hash,
                        'admin',
                        'Administration',
                        TRUE,
                        TRUE,
                        0,
                        0
                    )
                """),
                {
                    "id": admin_id,
                    "email": str(registration.email),
                    "full_name": registration.full_name,
                    "password_hash": hashed,
                },
            )

        print("\nADMINISTRATOR CREATED SUCCESSFULLY")
        print("User ID:", admin_id)
        print("Email:", registration.email)
        print("Role: admin")
        print("Active: True")
        print("Verified: True")

    except SQLAlchemyError:
        raise SystemExit(
            "Administrator provisioning failed. Transaction rolled back."
        ) from None

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
