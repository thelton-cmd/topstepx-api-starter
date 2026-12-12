"""Thin REST transport with auth, retry, and error handling.

Every gateway endpoint is a POST returning a ``{success, errorCode,
errorMessage, ...}`` envelope, so a single ``post()`` method covers the
whole API:

- attaches a fresh Bearer token from TokenManager
- on 401: forces one re-login and retries once
- on 429: waits and retries up to 3 times: Retry-After when the server sends it, otherwise
  1s, 2s, 4s, always with a little jitter on top. A Retry-After longer than 30s is reported
  at once instead of blocking, and an order (/Order/place, /Order/modify) is never sent
  again automatically: it goes out when the trader sent it or not at all. Closing a
  position is retried for at most 5 seconds in all, so a close cannot land long after
  the click.
  (limits: History/retrieveBars 50 req/30s, all other endpoints 200 req/60s)
- on success=false: raises ApiError with the gateway's error code
"""

from __future__ import annotations

import random
import time
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from .auth import TokenManager, retry_after_seconds
from .config import Settings
from .exceptions import ApiError, AuthenticationError, RateLimitError, TopstepXError

MAX_RATE_LIMIT_RETRIES = 3
MAX_RETRY_WAIT = 30.0  # seconds; a longer Retry-After raises RateLimitError instead of blocking the caller
RETRY_JITTER = 0.25  # each wait is stretched by up to this fraction, so limited clients do not retry in step
# A rate-limited order is never sent again automatically: a retry could put it in the market
# seconds after the trader sent it.
NO_RETRY_PATHS = frozenset({"/Order/place", "/Order/modify"})
# Closing a position is the way out, so it is retried, but only for a few seconds in all: a close
# that lands long after the click could act on a position opened since.
BRIEF_RETRY_PATHS = frozenset({"/Position/closeContract", "/Position/partialCloseContract"})
BRIEF_RETRY_BUDGET = 5.0  # seconds


class ApiHttp:
    def __init__(
        self,
        settings: Settings,
        tokens: TokenManager,
        transport: httpx.BaseTransport | None = None,  # injection point for tests
    ):
        self._tokens = tokens
        self._client = httpx.Client(base_url=settings.api_base, timeout=30.0, transport=transport)
        self._observers: list[Callable[[dict], Any]] = []

    def add_observer(self, callback: Callable[[dict], Any]) -> None:
        """Register ``callback(record)`` to run after every REST call, successful or not.

        ``record`` carries ``time`` (ISO, UTC), ``path``, ``request`` (the JSON body as sent),
        ``status`` (HTTP status, or None if the request never got out), ``response`` (the parsed
        envelope, or the raw text for a non-JSON/non-200 reply, cut to 2000 chars), ``error``
        (message or None) and ``duration_ms``. The Authorization header is never included.
        Observer exceptions are swallowed so an observer can never break a call.
        """
        self._observers.append(callback)

    def post(self, path: str, json: dict | None = None) -> dict:
        payload = json or {}
        meta: dict = {"status": None, "response": None}
        started = time.perf_counter()
        error: str | None = None
        try:
            return self._post(path, payload, meta)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            raise
        finally:
            if self._observers:
                record = {
                    "time": datetime.now(timezone.utc).isoformat(),
                    "path": path,
                    "request": payload,
                    "status": meta["status"],
                    "response": meta["response"],
                    "error": error,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                }
                for callback in list(self._observers):
                    try:
                        callback(record)
                    except Exception:  # noqa: BLE001 - observers never break a call
                        pass

    def _post(self, path: str, payload: dict, meta: dict) -> dict:
        retried_auth = False
        rate_limit_tries = 0

        waited = 0.0
        while True:
            token = self._tokens.get_token()
            try:
                response = self._client.post(
                    path,
                    json=payload,
                    headers={"Authorization": f"Bearer {token}"},
                )
            except httpx.TransportError as exc:
                raise TopstepXError(
                    f"Could not reach the TopstepX API while calling {path}: {exc}. "
                    "Check your internet connection and try again."
                ) from exc

            meta["status"] = response.status_code
            if response.status_code == 401:
                if retried_auth:
                    raise AuthenticationError(
                        f"Still unauthorized on {path} after re-login. {AuthenticationError.DEFAULT_HINT}"
                    )
                retried_auth = True
                self._tokens.invalidate(token)
                continue

            if response.status_code == 429:
                asked = retry_after_seconds(response)
                if path in NO_RETRY_PATHS:
                    raise RateLimitError(path, asked, retried=False)
                if rate_limit_tries >= MAX_RATE_LIMIT_RETRIES:
                    raise RateLimitError(path, asked)
                if asked is not None and asked > MAX_RETRY_WAIT:
                    raise RateLimitError(path, asked, retried=rate_limit_tries > 0)
                delay = asked if asked is not None else float(2**rate_limit_tries)
                # Never sooner than the server asked: the jitter only adds.
                delay *= random.uniform(1.0, 1.0 + RETRY_JITTER)
                if path in BRIEF_RETRY_PATHS and waited + delay > BRIEF_RETRY_BUDGET:
                    raise RateLimitError(path, asked, retried=rate_limit_tries > 0)
                rate_limit_tries += 1
                waited += delay
                time.sleep(delay)
                continue

            if response.status_code != 200:
                meta["response"] = response.text[:2000]
                raise TopstepXError(
                    f"HTTP {response.status_code} from {path}: {response.text[:200]}"
                )

            try:
                body = response.json()
            except ValueError as exc:
                meta["response"] = response.text[:2000]
                raise ApiError(
                    path,
                    "the API returned HTTP 200 but the response was not valid JSON; "
                    "retry the request, and check the API status if it continues",
                ) from exc

            meta["response"] = body
            if not isinstance(body, dict):
                raise ApiError(
                    path,
                    f"expected a JSON object envelope, received {type(body).__name__}",
                )
            if body.get("success") is False:
                raise ApiError.from_envelope(path, body)
            if body.get("success") is not True:
                raise ApiError(
                    path,
                    "response envelope is missing the required success=true field",
                    body=body,
                )
            return body

    def close(self) -> None:
        self._client.close()
