"""
Configure application database permissions.

Revision ID: 30d141277ac3
Revises: a010e8a902ba
"""

from collections.abc import Sequence

from alembic import op

revision: str = "30d141277ac3"

down_revision: str | Sequence[str] | None = "a010e8a902ba"

branch_labels: str | Sequence[str] | None = None

depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Configure restricted application permissions."""

    op.execute(
        """
        GRANT USAGE
        ON SCHEMA nexus
        TO nexus_user
        """
    )

    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE
        ON TABLE nexus.agents, nexus.tasks
        TO nexus_user
        """
    )

    op.execute(
        """
        REVOKE DELETE, TRUNCATE, REFERENCES, TRIGGER
        ON TABLE nexus.agents, nexus.tasks
        FROM nexus_user
        """
    )

    op.execute(
        """
        REVOKE ALL PRIVILEGES
        ON TABLE nexus.alembic_version
        FROM nexus_user
        """
    )


def downgrade() -> None:
    """Remove application table permissions."""

    op.execute(
        """
        REVOKE SELECT, INSERT, UPDATE
        ON TABLE nexus.agents, nexus.tasks
        FROM nexus_user
        """
    )
