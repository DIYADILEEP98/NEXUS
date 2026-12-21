"""NEXUS - Authentication REST API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.passwords import PasswordPolicyError
from app.schemas.auth import (
    LogoutResponse,
    RefreshTokenRequest,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)
from app.services.auth import (
    AuthenticationError,
    RegistrationError,
    auth_service,
)


class SecureAuthRoute(APIRoute):
    """Prevent sensitive validation inputs appearing in responses."""

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def secure_handler(request: Request) -> Response:
            try:
                response = await original_handler(request)

            except RequestValidationError:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid authentication request.",
                    headers={"Cache-Control": "no-store"},
                ) from None

            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"

            return response

        return secure_handler


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
    route_class=SecureAuthRoute,
)

bearer_scheme = HTTPBearer(auto_error=False)


def get_access_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> str:
    """Extract an HTTP Bearer token."""

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        )

    return credentials.credentials


AccessToken = Annotated[str, Depends(get_access_token)]


def get_current_user(token: AccessToken) -> UserResponse:
    """Resolve the authenticated user."""

    try:
        return auth_service.get_current_user(token)

    except AuthenticationError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token.",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        ) from None


CurrentUser = Annotated[
    UserResponse,
    Depends(get_current_user),
]


@router.post(
    "/register",
    status_code=202,
    summary="Register a new user account",
)
def register(request: UserRegister) -> dict[str, str]:
    """Register an unverified viewer account."""

    try:
        auth_service.register(request)

    except RegistrationError:
        pass

    except PasswordPolicyError:
        raise HTTPException(
            status_code=422,
            detail="Password does not satisfy security requirements.",
            headers={"Cache-Control": "no-store"},
        ) from None

    return {
        "message": (
            "If registration is eligible, the account will require verification."
        )
    }


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and issue JWT tokens",
)
def login(request: UserLogin) -> TokenResponse:
    """Authenticate an active verified user."""

    try:
        return auth_service.login(request)

    except AuthenticationError:
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials or account unavailable.",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        ) from None


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Retrieve authenticated user profile",
)
def read_profile(user: CurrentUser) -> UserResponse:
    """Return the current authenticated user's public profile."""

    return user


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Revoke all account sessions",
)
def logout(token: AccessToken) -> LogoutResponse:
    """Invalidate all outstanding account tokens."""

    try:
        return auth_service.logout(token)

    except AuthenticationError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token.",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        ) from None


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token and issue new credentials",
)
def refresh_tokens(request: RefreshTokenRequest) -> TokenResponse:
    """Rotate a valid refresh token."""

    try:
        return auth_service.refresh_tokens(request.refresh_token.get_secret_value())

    except AuthenticationError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired refresh token.",
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        ) from None
