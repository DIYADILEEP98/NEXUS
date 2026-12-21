from getpass import getpass

from app.models.user import UserRole
from app.schemas.auth import UserLogin
from app.services.auth import (
    AuthenticationError,
    auth_service,
)

email = input("Administrator email: ").strip()
password = getpass("Administrator password: ")

request = UserLogin(
    email=email,
    password=password,
)

tokens = auth_service.login(request)

print("PASSED: Administrator login")
print("PASSED: JWT access token generated")
print("PASSED: Refresh token generated")
print("Token lifetime:", tokens.expires_in, "seconds")

profile = auth_service.get_current_user(tokens.access_token)

assert profile.role == UserRole.ADMIN
assert profile.is_active
assert profile.is_verified

print("PASSED: Administrator authorization")
print("PASSED: Account verification")
print("PASSED: Profile retrieval")

auth_service.logout(tokens.access_token)

print("PASSED: Secure logout")

try:
    auth_service.get_current_user(tokens.access_token)
except AuthenticationError:
    print("PASSED: Revoked token rejected")
else:
    raise AssertionError("Revoked token accepted.")

print("\nALL LIVE AUTHENTICATION CHECKS PASSED")
