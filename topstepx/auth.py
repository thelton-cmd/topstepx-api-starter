"""Session token management.

The gateway issues a JWT valid for roughly 24 hours. ``TokenManager`` logs
in on first use, then transparently refreshes the token whenever it gets
within 30 minutes of expiry. ``get_token()`` is the single source of truth
for both the REST client and the SignalR hubs.
"""

from __future__ import annotations

import base64
import json
import math
import threading
from datetime import datetime, timedelta, timezone

import httpx

from .config import Settings
from .exceptions import AuthenticationError, RateLimitError, TopstepXError


def retry_after_seconds(response: httpx.Response) -> float | None:
    """The Retry-After header as a positive number of seconds, or None when it is missing,
    a date, or not a usable number."""
    value = response.headers.get("Retry-After")
    try:
        seconds = float(value) if value else None
    except ValueError:
        return None
    return seconds if seconds is not None and math.isfinite(seconds) and seconds > 0 else None


class TokenManager:
    REFRESH_MARGIN = timedelta(minutes=30)

    def __init__(self, settings: Settings, http_client: httpx.Client | None = None):
        self._settings = settings
        self._owns_http = http_client is None
        # Own client with no auth header — avoids recursion with ApiHttp.
        self._http = http_client or httpx.Client(base_url=settings.api_base, timeout=30.0)
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires_at: datetime | None = None

    def get_token(self) -> str:
        """Return a valid token, logging in or refreshing as needed.

        Safe to call from any thread. The real-time hubs call it on every
        connection attempt, so long-running streams pick up refreshed tokens.
        """
        with self._lock:
            now = datetime.now(timezone.utc)
            if self._token is None:
                return self._login_locked()
            if self._expires_at is not None and now >= self._expires_at - self.REFRESH_MARGIN:
                return self._validate_locked()
            return self._token

    def login(self) -> str:
        with self._lock:
            return self._login_locked()

    def validate(self) -> str:
        with self._lock:
            return self._validate_locked()

    def invalidate(self, rejected: str | None = None) -> None:
        """Drop the cached token so the next get_token() performs a fresh login.

        Pass the token that was refused: if the cached one is already a different token (REST
        or the other hub has logged in again since), it is kept.
        """
        with self._lock:
            if rejected is not None and rejected != self._token:
                return
            self._token = None
            self._expires_at = None

    def close(self) -> None:
        """Close the internally-created login client, if this manager owns it."""
        if self._owns_http:
            self._http.close()

    # -- internals (caller must hold self._lock) ----------------------------

    def _login_locked(self) -> str:
        try:
            response = self._http.post(
                "/Auth/loginKey",
                json={"userName": self._settings.username, "apiKey": self._settings.api_key},
            )
        except httpx.TransportError as exc:
            raise TopstepXError(
                f"Could not reach the TopstepX API login endpoint: {exc}. "
                "Check your internet connection and try again."
            ) from exc
        if response.status_code == 401:
            raise AuthenticationError()
        if response.status_code == 429:
            # Not retried here: this runs under the token lock, and the callers (REST calls,
            # hub reconnects) already decide when to try again.
            raise RateLimitError("/Auth/loginKey", retry_after_seconds(response), retried=False)
        if response.status_code != 200:
            raise TopstepXError(
                f"Login request failed with HTTP {response.status_code}: {response.text[:200]}"
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise AuthenticationError(
                "Login returned HTTP 200 but the response was not valid JSON. "
                f"Retry the request. {AuthenticationError.DEFAULT_HINT}"
            ) from exc
        if not isinstance(body, dict):
            raise AuthenticationError(
                f"Login returned an unexpected {type(body).__name__} response. "
                f"{AuthenticationError.DEFAULT_HINT}"
            )
        token = body.get("token")
        if body.get("success") is not True or not isinstance(token, str) or not token:
            # Pass the server's own explanation along when it sends one (for example, unsigned
            # agreements or a missing API subscription); it names a different fix than the default.
            detail = body.get("errorMessage")
            said = f" The server said: {detail.strip()}" if isinstance(detail, str) and detail.strip() else ""
            raise AuthenticationError(
                f"Login rejected (errorCode={body.get('errorCode')}).{said} "
                f"{AuthenticationError.DEFAULT_HINT}"
            )
        self._store(token)
        return token

    def _validate_locked(self) -> str:
        try:
            response = self._http.post(
                "/Auth/validate",
                headers={"Authorization": f"Bearer {self._token}"},
            )
            body = response.json() if response.status_code == 200 else {}
        except (httpx.TransportError, ValueError):
            body = {}
        if isinstance(body, dict) and body.get("success") is True:
            # The gateway may return a refreshed token; fall back to the current one.
            token = body.get("newToken") or body.get("token") or self._token
            if isinstance(token, str) and token:
                self._store(token)
                return token
        # Validation failed or returned a malformed envelope — perform a fresh login.
        return self._login_locked()

    def _store(self, token: str) -> None:
        self._token = token
        self._expires_at = self._decode_exp(token)

    @staticmethod
    def _decode_exp(token: str) -> datetime | None:
        """Read the JWT 'exp' claim without verifying the signature (stdlib only)."""
        try:
            payload_b64 = token.split(".")[1]
            payload_b64 += "=" * (-len(payload_b64) % 4)  # restore stripped padding
            payload = json.loads(base64.urlsafe_b64decode(payload_b64))
            return datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        except (IndexError, KeyError, ValueError):
            return None

    @property
    def expires_at(self) -> datetime | None:
        return self._expires_at
