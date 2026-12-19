"""NEXUS automated database setup."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
SCRIPTS = ROOT / "scripts"


def run_step(
    name: str,
    command: list[str],
    directory: Path,
) -> None:
    """Execute a setup step."""

    print(f"\n[RUNNING] {name}", flush=True)

    subprocess.run(
        command,
        cwd=directory,
        check=True,
    )

    print(f"[PASS] {name}", flush=True)


def main() -> None:
    """Initialize and verify database infrastructure."""

    python = sys.executable

    print("=" * 50)
    print("NEXUS DATABASE SETUP")
    print("=" * 50)

    try:
        run_step(
            "Validate Docker Compose",
            ["docker", "compose", "config", "--quiet"],
            ROOT,
        )

        run_step(
            "Start PostgreSQL",
            [
                "docker",
                "compose",
                "up",
                "-d",
                "--wait",
                "--wait-timeout",
                "60",
                "postgres",
            ],
            ROOT,
        )

        run_step(
            "Bootstrap database",
            [
                python,
                str(SCRIPTS / "bootstrap_database.py"),
            ],
            ROOT,
        )

        run_step(
            "Apply database migrations",
            [
                python,
                "-m",
                "alembic",
                "upgrade",
                "head",
            ],
            BACKEND,
        )

        run_step(
            "Verify migration consistency",
            [
                python,
                "-m",
                "alembic",
                "check",
            ],
            BACKEND,
        )

        run_step(
            "Verify database connection",
            [
                python,
                str(SCRIPTS / "check_database.py"),
            ],
            ROOT,
        )

        run_step(
            "Run database integration tests",
            [
                python,
                "-m",
                "pytest",
                "tests/test_database.py",
                "-q",
            ],
            BACKEND,
        )

        print("\n" + "=" * 50)
        print("[SUCCESS] NEXUS database setup completed")
        print("=" * 50)

    except subprocess.CalledProcessError as error:
        print(f"\n[FAILED] Exit code: {error.returncode}")
        sys.exit(1)

    except OSError as error:
        print(f"\n[ERROR] {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
