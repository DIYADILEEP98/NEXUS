"""NEXUS - Authentication session repository."""

import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.auth_session import AuthSession
from app.schemas.auth import TokenPayload


class SessionRepository:
    """Manage persistent refresh token sessions."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def fingerprint(token: str) -> str:
        """Store only the SHA-256 token fingerprint."""

        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create(
        self,
        token: str,
        claims: TokenPayload,
        family_id: UUID | None = None,
        rotation_count: int = 0,
    ) -> AuthSession:
        """Persist a verified refresh token."""

        if claims.token_type != "refresh":
            raise ValueError("Refresh token required.")

        if rotation_count < 0:
            raise ValueError("Invalid rotation count.")

        expires_at = datetime.fromtimestamp(
            claims.exp,
            tz=UTC,
        )

        if expires_at <= datetime.now(UTC):
            raise ValueError("Expired refresh token.")

        session = AuthSession(
            user_id=claims.sub,
            family_id=family_id or uuid4(),
            token_id=claims.jti,
            token_hash=self.fingerprint(token),
            token_version=claims.token_version,
            rotation_count=rotation_count,
            expires_at=expires_at,
        )

        self.db.add(session)
        self.db.flush()

        return session

    def get_by_token_id(
        self,
        token_id: UUID,
    ) -> AuthSession | None:
        statement = select(AuthSession).where(AuthSession.token_id == token_id)

        return self.db.scalar(statement)

    def get_for_update(
        self,
        token_id: UUID,
    ) -> AuthSession | None:
        """Lock the session during token rotation."""

        statement = (
            select(AuthSession)
            .where(AuthSession.token_id == token_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self.db.scalar(statement)

    @staticmethod
    def is_active(session: AuthSession) -> bool:
        return session.revoked_at is None and session.expires_at > datetime.now(UTC)

    def matches_token(
        self,
        session: AuthSession,
        token: str,
    ) -> bool:
        return hmac.compare_digest(
            session.token_hash,
            self.fingerprint(token),
        )

    def rotate(
        self,
        current: AuthSession,
        new_token: str,
        new_claims: TokenPayload,
    ) -> AuthSession:
        """Replace an active refresh token within a transaction."""

        locked = self.get_for_update(current.token_id)

        if locked is None or not self.is_active(locked):
            raise ValueError("Session unavailable.")

        if new_claims.sub != locked.user_id:
            raise ValueError("Token owner mismatch.")

        if new_claims.token_version != locked.token_version:
            raise ValueError("Token version mismatch.")

        if new_claims.jti == locked.token_id:
            raise ValueError("Replacement token must be unique.")

        replacement = self.create(
            token=new_token,
            claims=new_claims,
            family_id=locked.family_id,
            rotation_count=locked.rotation_count + 1,
        )

        now = datetime.now(UTC)

        locked.last_used_at = now
        locked.revoked_at = now
        locked.revocation_reason = "rotated"
        locked.replaced_by_token_id = replacement.token_id

        self.db.flush()

        return replacement

    def revoke_family(
        self,
        user_id: UUID,
        family_id: UUID,
        reason: str = "token_reuse_detected",
    ) -> int:
        """Invalidate all remaining tokens in a family."""

        statement = (
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.family_id == family_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=datetime.now(UTC),
                revocation_reason=reason,
            )
            .returning(AuthSession)
            .execution_options(
                synchronize_session=False,
                populate_existing=True,
            )
        )

        return len(self.db.scalars(statement).all())

    def revoke_all(
        self,
        user_id: UUID,
        reason: str = "logout",
    ) -> int:
        """Revoke all outstanding user sessions."""

        statement = (
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(
                revoked_at=datetime.now(UTC),
                revocation_reason=reason,
            )
            .returning(AuthSession)
            .execution_options(
                synchronize_session=False,
                populate_existing=True,
            )
        )

        return len(self.db.scalars(statement).all())

    def list_active(
        self,
        user_id: UUID,
    ) -> list[AuthSession]:
        """Retrieve unexpired and unrevoked sessions."""

        statement = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > datetime.now(UTC),
            )
            .order_by(AuthSession.created_at.desc())
        )

        return list(self.db.scalars(statement).all())
