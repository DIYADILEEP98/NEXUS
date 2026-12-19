"""NEXUS automated database infrastructure setup."""

import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
SQL_FILE = ROOT / "deployment" / "database" / "bootstrap.sql"

config = dotenv_values(ENV_FILE)

PSQL = [
    "docker",
    "compose",
    "exec",
    "-T",
    "postgres",
    "psql",
    "-X",
    "-v",
    "ON_ERROR_STOP=1",
    "-U",
    "nexus_admin",
    "-d",
    "nexus_db",
]


def run_command(
    command: list[str],
    input_data: str | None = None,
) -> str:
    """Execute a command and return its output."""

    result = subprocess.run(
        command,
        cwd=ROOT,
        input=input_data,
        capture_output=True,
        text=True,
        check=True,
    )

    return result.stdout.strip()


def validate_environment() -> None:
    """Validate required configuration."""

    required = (
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "DB_USER",
        "DB_PASSWORD",
    )

    for key in required:
        if not config.get(key):
            raise ValueError(f"Missing configuration: {key}")

    if config["DB_USER"] != "nexus_user":
        raise ValueError("Unexpected application user")

    if config["POSTGRES_DB"] != "nexus_db":
        raise ValueError("Unexpected database")

    if config["POSTGRES_USER"] != "nexus_admin":
        raise ValueError("Unexpected database administrator")

    if not SQL_FILE.is_file():
        raise FileNotFoundError("Bootstrap SQL file missing")

    print("[PASS] Environment configuration validated")


def check_database() -> None:
    """Verify PostgreSQL availability."""

    result = run_command(PSQL + ["-At", "-c", "SELECT 1;"])

    if result != "1":
        raise RuntimeError("Database unavailable")

    print("[PASS] PostgreSQL connection established")


def bootstrap_database() -> None:
    """Create roles and configure schema permissions."""

    sql = SQL_FILE.read_text(encoding="utf-8-sig")

    run_command(PSQL, sql)

    print("[PASS] Database infrastructure configured")


def configure_password() -> None:
    """Initialize the application password when missing."""

    query = """
        SELECT rolpassword IS NULL
        FROM pg_authid
        WHERE rolname = 'nexus_user';
    """

    result = run_command(PSQL + ["-At", "-c", query])

    if result == "t":
        password = config["DB_PASSWORD"]

        if not password or "\n" in password or "\r" in password:
            raise ValueError("Invalid application password")

        run_command(
            PSQL + ["-c", r"\password nexus_user"],
            f"{password}\n{password}\n",
        )

        print("[PASS] Application password initialized")

    elif result == "f":
        print("[PASS] Existing application password preserved")

    else:
        raise RuntimeError("Application role unavailable")


def main() -> None:
    """Run the database bootstrap workflow."""

    print("\nNEXUS Database Bootstrap")
    print("-" * 40)

    try:
        validate_environment()
        check_database()
        bootstrap_database()
        configure_password()

        print("-" * 40)
        print("[SUCCESS] Database bootstrap completed")

    except subprocess.CalledProcessError as error:
        print("[ERROR] Database command failed")
        print(error.stderr.strip())
        sys.exit(1)

    except (OSError, ValueError, RuntimeError) as error:
        print(f"[ERROR] {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
