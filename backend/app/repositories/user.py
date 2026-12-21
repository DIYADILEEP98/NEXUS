"""NEXUS - User authentication repository."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, undefer

from app.models.user import User


class DuplicateUserError(Exception):
    """Email address already registered."""


class UserRepository:
    """Database operations for authentication."""

    MAX_FAILED_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def normalize_email(email: str) -> str:
        return email.strip().lower()

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        statement = select(User).where(
            func.lower(func.btrim(User.email)) == self.normalize_email(email)
        )

        return self.db.scalar(statement)

    def get_for_authentication(
        self,
        email: str,
    ) -> User | None:
        statement = (
            select(User)
            .options(undefer(User.password_hash))
            .where(func.lower(func.btrim(User.email)) == self.normalize_email(email))
            .execution_options(populate_existing=True)
        )

        return self.db.scalar(statement)

    def get_for_update(self, user_id: UUID) -> User | None:
        statement = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self.db.scalar(statement)

    def email_exists(self, email: str) -> bool:
        statement = select(
            select(User.id)
            .where(func.lower(func.btrim(User.email)) == self.normalize_email(email))
            .exists()
        )

        return bool(self.db.scalar(statement))

    def create(
        self,
        email: str,
        full_name: str,
        password_hash: str,
    ) -> User:
        if not password_hash.startswith("$argon2id$"):
            raise ValueError("Argon2id password hash required.")

        statement = text(
            """
            INSERT INTO nexus.users (
                id,
                email,
                full_name,
                password_hash
            )
            VALUES (
                :id,
                :email,
                :full_name,
                :password_hash
            )
            ON CONFLICT (lower(btrim(email)))
            DO NOTHING
            RETURNING id
            """
        )

        user_id = self.db.execute(
            statement,
            {
                "id": uuid4(),
                "email": self.normalize_email(email),
                "full_name": full_name.strip(),
                "password_hash": password_hash,
            },
        ).scalar_one_or_none()

        if user_id is None:
            raise DuplicateUserError("Account already exists.")

        user = self.get_by_id(user_id)

        if user is None:
            raise RuntimeError("Unable to retrieve created user.")

        return user

    @staticmethod
    def is_locked(user: User) -> bool:
        return user.locked_until is not None and user.locked_until > datetime.now(UTC)

    def record_failed_login(self, user_id: UUID) -> User:
        user = self.get_for_update(user_id)

        if user is None:
            raise LookupError("User unavailable.")

        if self.is_locked(user):
            return user

        if user.locked_until is not None:
            user.failed_login_attempts = 0
            user.locked_until = None

        user.failed_login_attempts += 1

        if user.failed_login_attempts >= self.MAX_FAILED_ATTEMPTS:
            user.locked_until = datetime.now(UTC) + timedelta(
                minutes=self.LOCKOUT_MINUTES
            )

        self.db.flush()

        return user

    def record_successful_login(
        self,
        user_id: UUID,
        expected_version: int,
    ) -> User:
        user = self.get_for_update(user_id)

        if user is None:
            raise LookupError("User unavailable.")

        if (
            not user.is_active
            or not user.is_verified
            or self.is_locked(user)
            or user.token_version != expected_version
        ):
            raise PermissionError("Login unavailable.")

        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = datetime.now(UTC)

        self.db.flush()

        return user

    def revoke_all_tokens(self, user_id: UUID) -> User:
        user = self.get_for_update(user_id)

        if user is None:
            raise LookupError("User unavailable.")

        user.token_version += 1

        self.db.flush()

        return user
