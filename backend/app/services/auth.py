"""NEXUS - Enterprise authentication service."""

from functools import lru_cache

from app.core.passwords import password_service
from app.core.tokens import TokenError, token_service
from app.database.session import create_session
from app.repositories.auth_session import SessionRepository
from app.repositories.user import (
    DuplicateUserError,
    UserRepository,
)
from app.schemas.auth import (
    LogoutResponse,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)


class AuthenticationError(Exception):
    """Authentication was unsuccessful."""


class RegistrationError(Exception):
    """Registration was unsuccessful."""


@lru_cache(maxsize=1)
def get_dummy_hash() -> str:
    """Provide a reusable hash for unknown accounts."""

    return password_service.hash_password(password_service.generate_password())


class AuthenticationService:
    """Manage authentication operations and transactions."""

    LOGIN_ERROR = "Invalid credentials or account unavailable."
    TOKEN_ERROR = "Invalid or expired authentication token."

    def register(self, request: UserRegister) -> UserResponse:
        """Register an unverified viewer account."""

        password_hash = password_service.hash_password(
            request.password.get_secret_value()
        )

        try:
            with create_session() as db, db.begin():
                repository = UserRepository(db)

                user = repository.create(
                    email=str(request.email),
                    full_name=request.full_name,
                    password_hash=password_hash,
                )

                response = UserResponse.model_validate(user)

        except DuplicateUserError as exc:
            raise RegistrationError("Unable to register account.") from exc

        return response

    def login(self, request: UserLogin) -> TokenResponse:
        """Authenticate credentials and issue a token pair."""

        password = request.password.get_secret_value()
        dummy_hash = get_dummy_hash()

        with create_session() as db:
            repository = UserRepository(db)

            user = repository.get_for_authentication(str(request.email))

            if user is None:
                password_service.verify_password(
                    password,
                    dummy_hash,
                )

                raise AuthenticationError(self.LOGIN_ERROR)

            user_id = user.id
            version = user.token_version
            password_hash = user.password_hash

        valid = password_service.verify_password(
            password,
            password_hash,
        )

        if not valid:
            with create_session() as db, db.begin():
                repository = UserRepository(db)

                current = repository.get_for_update(user_id)

                if (
                    current is not None
                    and current.is_active
                    and current.is_verified
                    and current.token_version == version
                    and not repository.is_locked(current)
                ):
                    repository.record_failed_login(user_id)

            raise AuthenticationError(self.LOGIN_ERROR)

        try:
            with create_session() as db, db.begin():
                repository = UserRepository(db)

                authenticated = repository.record_successful_login(
                    user_id=user_id,
                    expected_version=version,
                )

                if authenticated.password_hash != password_hash:
                    raise AuthenticationError(self.LOGIN_ERROR)

                tokens = token_service.create_token_pair(
                    user_id=authenticated.id,
                    token_version=authenticated.token_version,
                )

                refresh_claims = token_service.decode_token(
                    tokens.refresh_token,
                    "refresh",
                )

                SessionRepository(db).create(
                    token=tokens.refresh_token,
                    claims=refresh_claims,
                )

        except (PermissionError, LookupError) as exc:
            raise AuthenticationError(self.LOGIN_ERROR) from exc

        return tokens

    def get_current_user(
        self,
        access_token: str,
    ) -> UserResponse:
        """Validate an access token against current database state."""

        try:
            claims = token_service.decode_token(
                access_token,
                "access",
            )

        except TokenError as exc:
            raise AuthenticationError(self.TOKEN_ERROR) from exc

        with create_session() as db:
            repository = UserRepository(db)

            user = repository.get_by_id(claims.sub)

            if (
                user is None
                or not user.is_active
                or not user.is_verified
                or repository.is_locked(user)
                or user.token_version != claims.token_version
            ):
                raise AuthenticationError(self.TOKEN_ERROR)

            return UserResponse.model_validate(user)

    def logout(self, access_token: str) -> LogoutResponse:
        """Revoke every outstanding token for the account."""

        try:
            claims = token_service.decode_token(
                access_token,
                "access",
            )

        except TokenError as exc:
            raise AuthenticationError(self.TOKEN_ERROR) from exc

        with create_session() as db, db.begin():
            repository = UserRepository(db)

            user = repository.get_for_update(claims.sub)

            if user is None or user.token_version != claims.token_version:
                raise AuthenticationError(self.TOKEN_ERROR)

            repository.revoke_all_tokens(user.id)
            SessionRepository(db).revoke_all(
                user.id,
                reason="logout",
            )

        return LogoutResponse()

    def refresh_tokens(self, refresh_token: str) -> TokenResponse:
        """Rotate refresh tokens and detect token reuse."""

        try:
            claims = token_service.decode_token(
                refresh_token,
                "refresh",
            )
        except TokenError as exc:
            raise AuthenticationError(self.TOKEN_ERROR) from exc

        replacement = None

        with create_session() as db, db.begin():
            users = UserRepository(db)
            sessions = SessionRepository(db)

            user = users.get_for_update(claims.sub)

            if (
                user is None
                or not user.is_active
                or not user.is_verified
                or users.is_locked(user)
                or user.token_version != claims.token_version
            ):
                raise AuthenticationError(self.TOKEN_ERROR)

            current = sessions.get_for_update(claims.jti)

            if (
                current is None
                or current.user_id != user.id
                or current.token_version != claims.token_version
                or not sessions.matches_token(
                    current,
                    refresh_token,
                )
            ):
                raise AuthenticationError(self.TOKEN_ERROR)

            if current.revoked_at is not None:
                if current.revocation_reason == "rotated":
                    sessions.revoke_all(
                        user.id,
                        reason="token_reuse_detected",
                    )

                    users.revoke_all_tokens(user.id)

            elif sessions.is_active(current):
                replacement = token_service.create_token_pair(
                    user_id=user.id,
                    token_version=user.token_version,
                )

                replacement_claims = token_service.decode_token(
                    replacement.refresh_token,
                    "refresh",
                )

                sessions.rotate(
                    current=current,
                    new_token=replacement.refresh_token,
                    new_claims=replacement_claims,
                )

        # Reject replay only after revocation has committed.
        if replacement is None:
            raise AuthenticationError(self.TOKEN_ERROR)

        return replacement


auth_service = AuthenticationService()
