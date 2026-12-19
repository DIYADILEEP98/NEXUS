"""
NEXUS - Database Connection Diagnostic

Validates PostgreSQL connectivity, application identity,
database permissions and schema configuration.
"""

from pathlib import Path

import pg8000.dbapi
from dotenv import dotenv_values

# ==========================================
# Project configuration
# ==========================================

BASE_DIR = Path(__file__).resolve().parents[1]

ENV_FILE = BASE_DIR / ".env"


# ==========================================
# Database diagnostic function
# ==========================================


def check_database() -> None:
    """Verify the NEXUS PostgreSQL configuration."""

    print("=" * 55)
    print("NEXUS - Database Connection Diagnostic")
    print("=" * 55)

    # Load environment configuration.
    config = dotenv_values(ENV_FILE)

    # Define required environment variables.
    required_variables = [
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "DB_USER",
        "DB_PASSWORD",
    ]

    # Identify missing configuration values.
    missing = [key for key in required_variables if not config.get(key)]

    if missing:
        print("[FAIL] Missing environment variables:")
        print(", ".join(missing))
        raise SystemExit(1)

    print("[PASS] Environment configuration loaded")

    # Prevent accidental administrator connections.
    if config["DB_USER"] != "nexus_user":
        print("[FAIL] Expected application user nexus_user")
        raise SystemExit(1)

    print("[PASS] Application account configured")

    connection = None

    try:
        # Establish the PostgreSQL connection.
        connection = pg8000.dbapi.connect(
            host=config["POSTGRES_HOST"],
            port=int(config["POSTGRES_PORT"] or "5432"),
            database=config["POSTGRES_DB"],
            user=config["DB_USER"],
            password=config["DB_PASSWORD"],
            timeout=5,
        )

        print("[PASS] PostgreSQL connection established")

        # Create a cursor for SQL execution.
        cursor = connection.cursor()

        # Retrieve database information.
        cursor.execute(
            """
            SELECT
                current_database(),
                current_user,
                current_schema(),
                current_setting('server_version');
            """
        )

        result = cursor.fetchone()

        if result is None:
            print("[FAIL] Database information unavailable")
            raise SystemExit(1)

        database, user, schema, version = result

        print()
        print("Database Information")
        print("-" * 55)

        print(f"Database name  : {database}")
        print(f"Connected user : {user}")
        print(f"Active schema  : {schema}")
        print(f"Server version : {version}")

        # Validate database identity.
        if database != "nexus_db":
            print("[FAIL] Unexpected database")
            raise SystemExit(1)

        if user != "nexus_user":
            print("[FAIL] Unexpected database user")
            raise SystemExit(1)

        if schema != "nexus":
            print("[FAIL] Unexpected database schema")
            raise SystemExit(1)

        print()
        print("[PASS] Database identity verified")

        # Verify database permissions.
        cursor.execute(
            """
            SELECT
                has_database_privilege(
                    current_user,
                    current_database(),
                    'CONNECT'
                ),
                has_schema_privilege(
                    current_user,
                    'nexus',
                    'USAGE'
                ),
                has_schema_privilege(
                    current_user,
                    'nexus',
                    'CREATE'
                ),
                has_schema_privilege(
                    current_user,
                    'public',
                    'CREATE'
                );
            """
        )

        permissions = cursor.fetchone()

        if permissions is None:
            print("[FAIL] Permissions unavailable")
            raise SystemExit(1)

        can_connect, can_use, can_create, can_create_public = permissions

        print()
        print("Permission Verification")
        print("-" * 55)

        print(f"Database connection : {can_connect}")
        print(f"Schema access       : {can_use}")
        print(f"Create tables       : {can_create}")
        print(f"Create public tables: {can_create_public}")

        # Validate least-privilege requirements.
        if not can_connect or not can_use or can_create or can_create_public:
            print("[FAIL] Unexpected database permissions")
            raise SystemExit(1)

        print()
        print("[PASS] Application permissions verified")

        # Verify elevated role privileges.
        cursor.execute(
            """
            SELECT
                rolsuper,
                rolcreatedb,
                rolcreaterole,
                rolreplication,
                rolbypassrls
            FROM pg_roles
            WHERE rolname = current_user;
            """
        )

        privileges = cursor.fetchone()

        if privileges is None or any(privileges):
            print("[FAIL] Unexpected elevated privileges")
            raise SystemExit(1)

        print("[PASS] Elevated privilege check passed")

        cursor.close()

    except (pg8000.dbapi.Error, OSError, ValueError) as error:
        print("[FAIL] Database diagnostic failed")
        print(f"Error type: {type(error).__name__}")
        print("Check database configuration and Docker status.")
        raise SystemExit(1)

    finally:
        if connection is not None:
            connection.close()
            print("[PASS] Database connection closed")

    print()
    print("=" * 55)
    print("NEXUS DATABASE DIAGNOSTIC PASSED")
    print("=" * 55)


# ==========================================
# Script entry point
# ==========================================

if __name__ == "__main__":
    check_database()
