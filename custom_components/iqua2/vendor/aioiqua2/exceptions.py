"""Exceptions raised by aioiqua2."""

from __future__ import annotations


class Iqua2Error(Exception):
    """Base exception for all aioiqua2 errors."""


class Iqua2ConnectionError(Iqua2Error):
    """Raised on network, timeout, or transient server errors."""


class Iqua2AuthError(Iqua2Error):
    """Raised when credentials or tokens are rejected (HTTP 401/403)."""


class Iqua2LoginCodeRequiredError(Iqua2AuthError):
    """Raised when the account requires an emailed one-time verification code."""

    def __init__(
        self,
        login_code_token: str,
        login_code_expires_at: str | None = None,
    ) -> None:
        super().__init__("Email verification code required to complete login")
        self.login_code_token = login_code_token
        self.login_code_expires_at = login_code_expires_at


class Iqua2RateLimitError(Iqua2Error):
    """Raised when the cloud API returns HTTP 429 Too Many Requests."""

    def __init__(self, message: str, retry_after: float = 60.0) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class Iqua2CommandError(Iqua2Error):
    """Raised when a device command or setting update fails."""
