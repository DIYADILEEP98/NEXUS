"""NEXUS - Password security service."""

import hashlib
import secrets
import unicodedata
from pathlib import Path

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError


class PasswordPolicyError(ValueError):
    """Password does not satisfy security requirements."""


class PasswordService:
    """Password hashing, verification and local screening."""

    MIN_LENGTH = 15
    MAX_LENGTH = 128

    BLOCKED_PASSWORDS = frozenset(
        {
            "password123456789",
            "123456789012345",
            "1234567890123456",
            "qwertyuiop123456",
            "administrator123",
            "letmein123456789",
            "nexuspassword123",
            "passwordpassword",
            "welcome123456789",
            "admin1234567890",
            "correct horse battery staple",
        }
    )

    def __init__(
        self,
        blocklist_path: Path | None = None,
    ) -> None:
        self.hasher = PasswordHash.recommended()
        self.blocked_hashes: set[str] = set()

        if blocklist_path is not None:
            self.load_blocklist(blocklist_path)

    @staticmethod
    def normalize(password: str) -> str:
        if not isinstance(password, str):
            raise PasswordPolicyError("Invalid password type.")

        return unicodedata.normalize("NFC", password)

    @staticmethod
    def fingerprint(password: str) -> str:
        return hashlib.sha256(password.encode("utf-8")).hexdigest()

    def load_blocklist(self, path: Path) -> None:
        """Load an offline SHA-256 password blocklist."""

        hashes = set()

        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                digest = line.strip().lower()

                if not digest:
                    continue

                if len(digest) != 64 or any(
                    char not in "0123456789abcdef" for char in digest
                ):
                    raise ValueError("Invalid blocklist entry.")

                hashes.add(digest)

        self.blocked_hashes = hashes

    def validate_password(self, password: str) -> str:
        password = self.normalize(password)

        if not self.MIN_LENGTH <= len(password) <= self.MAX_LENGTH:
            raise PasswordPolicyError("Password must contain 15 to 128 characters.")

        if not password.strip():
            raise PasswordPolicyError("Password cannot be blank.")

        if len(set(password)) == 1:
            raise PasswordPolicyError("Repeated-character password rejected.")

        if password.casefold() in self.BLOCKED_PASSWORDS:
            raise PasswordPolicyError("Common password rejected.")

        if self.fingerprint(password) in self.blocked_hashes:
            raise PasswordPolicyError("Blocked password rejected.")

        return password

    def hash_password(self, password: str) -> str:
        validated = self.validate_password(password)

        return self.hasher.hash(validated)

    def verify_password(
        self,
        password: str,
        password_hash: str,
    ) -> bool:
        if not password or not password_hash:
            return False

        normalized = self.normalize(password)

        if len(normalized) > self.MAX_LENGTH:
            return False

        try:
            return self.hasher.verify(
                normalized,
                password_hash,
            )
        except UnknownHashError, ValueError:
            return False

    def verify_and_update(
        self,
        password: str,
        password_hash: str,
    ) -> tuple[bool, str | None]:
        if not password or not password_hash:
            return False, None

        normalized = self.normalize(password)

        if len(normalized) > self.MAX_LENGTH:
            return False, None

        try:
            return self.hasher.verify_and_update(
                normalized,
                password_hash,
            )
        except UnknownHashError, ValueError:
            return False, None

    @staticmethod
    def generate_password() -> str:
        return secrets.token_urlsafe(32)


password_service = PasswordService()
