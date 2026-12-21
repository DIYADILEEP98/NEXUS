"""NEXUS - JWT authentication token service."""

import time
from typing import Literal
from uuid import UUID, uuid4

import jwt
from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import BASE_DIR
from app.schemas.auth import TokenPayload, TokenResponse


class TokenError(Exception):
    """Invalid authentication token."""


class TokenExpiredError(TokenError):
    """Expired authentication token."""


class TokenRevokedError(TokenError):
    """Revoked authentication token."""


class TokenSettings(BaseSettings):
    """JWT security configuration."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
        hide_input_in_errors=True,
    )

    JWT_SECRET_KEY: SecretStr = Field(min_length=64)
    JWT_ALGORITHM: Literal["HS256"] = "HS256"

    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=15,
        ge=1,
        le=60,
    )

    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7,
        ge=1,
        le=30,
    )

    JWT_ISSUER: str = Field(default="nexus-api", min_length=1)
    JWT_AUDIENCE: str = Field(default="nexus-client", min_length=1)


class TokenService:
    """Create and verify authentication tokens."""

    REQUIRED_CLAIMS = (
        "sub",
        "jti",
        "iss",
        "aud",
        "iat",
        "exp",
        "token_type",
        "token_version",
    )

    def __init__(self, settings: TokenSettings | None = None):
        self.settings = settings or TokenSettings()

    def _create_token(
        self,
        user_id: UUID,
        token_version: int,
        token_type: Literal["access", "refresh"],
    ) -> str:
        if not isinstance(user_id, UUID):
            raise ValueError("Invalid user identifier.")

        if type(token_version) is not int or token_version < 0:
            raise ValueError("Invalid token version.")

        now = int(time.time())

        if token_type == "access":
            lifetime = self.settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
        elif token_type == "refresh":
            lifetime = self.settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
        else:
            raise ValueError("Invalid token type.")

        payload = {
            "sub": str(user_id),
            "jti": str(uuid4()),
            "iss": self.settings.JWT_ISSUER,
            "aud": self.settings.JWT_AUDIENCE,
            "iat": now,
            "exp": now + lifetime,
            "token_type": token_type,
            "token_version": token_version,
        }

        return jwt.encode(
            payload,
            self.settings.JWT_SECRET_KEY.get_secret_value(),
            algorithm="HS256",
        )

    def create_access_token(
        self,
        user_id: UUID,
        token_version: int,
    ) -> str:
        return self._create_token(
            user_id,
            token_version,
            "access",
        )

    def create_refresh_token(
        self,
        user_id: UUID,
        token_version: int,
    ) -> str:
        return self._create_token(
            user_id,
            token_version,
            "refresh",
        )

    def create_token_pair(
        self,
        user_id: UUID,
        token_version: int,
    ) -> TokenResponse:
        return TokenResponse(
            access_token=self.create_access_token(
                user_id,
                token_version,
            ),
            refresh_token=self.create_refresh_token(
                user_id,
                token_version,
            ),
            expires_in=(self.settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60),
        )

    def decode_token(
        self,
        token: str,
        expected_type: Literal["access", "refresh"],
    ) -> TokenPayload:
        if not isinstance(token, str) or not token or len(token) > 8192:
            raise TokenError("Invalid authentication token.")

        try:
            payload = jwt.decode(
                token,
                self.settings.JWT_SECRET_KEY.get_secret_value(),
                algorithms=["HS256"],
                issuer=self.settings.JWT_ISSUER,
                audience=self.settings.JWT_AUDIENCE,
                options={
                    "require": list(self.REQUIRED_CLAIMS),
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "strict_aud": True,
                },
            )

            for claim in ("iat", "exp", "token_version"):
                if type(payload[claim]) is not int:
                    raise TokenError("Invalid numeric claim.")

            claims = TokenPayload.model_validate(payload)

        except jwt.ExpiredSignatureError as exc:
            raise TokenExpiredError("Token expired.") from exc

        except (
            jwt.InvalidTokenError,
            ValidationError,
            ValueError,
            TypeError,
            OverflowError,
        ) as exc:
            raise TokenError("Invalid authentication token.") from exc

        if claims.token_type != expected_type:
            raise TokenError("Incorrect token type.")

        if claims.exp <= claims.iat:
            raise TokenError("Invalid token lifetime.")

        maximum = (
            self.settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
            if expected_type == "access"
            else self.settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
        )

        if claims.exp - claims.iat > maximum:
            raise TokenError("Token lifetime exceeds policy.")

        return claims

    def verify_token(
        self,
        token: str,
        expected_type: Literal["access", "refresh"],
        current_token_version: int,
    ) -> TokenPayload:
        claims = self.decode_token(token, expected_type)

        if (
            type(current_token_version) is not int
            or claims.token_version != current_token_version
        ):
            raise TokenRevokedError("Token revoked.")

        return claims


token_service = TokenService()
