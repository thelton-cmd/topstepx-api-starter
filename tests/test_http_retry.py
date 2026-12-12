import httpx
import pytest

import topstepx.http as http_module
from topstepx.auth import TokenManager
from topstepx.exceptions import ApiError, AuthenticationError, RateLimitError
from topstepx.http import ApiHttp

from .conftest import make_jwt


@pytest.fixture
def tokens(settings, mock_client_factory):
    def login_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": True, "token": make_jwt()})

    return TokenManager(settings, http_client=mock_client_factory(login_handler))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    sleeps = []
    monkeypatch.setattr(http_module.time, "sleep", sleeps.append)
    monkeypatch.setattr(http_module.random, "uniform", lambda low, high: low)  # no jitter unless a test asks
    return sleeps


def make_api(settings, tokens, handler) -> ApiHttp:
    return ApiHttp(settings, tokens, transport=httpx.MockTransport(handler))


def test_success_envelope_returned(settings, tokens):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"].startswith("Bearer ")
        return httpx.Response(200, json={"success": True, "contracts": []})

    body = make_api(settings, tokens, handler).post("/Contract/search", {"searchText": "ES"})
    assert body["success"] is True


def test_401_relogins_once_then_succeeds(settings, tokens):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(401)
        return httpx.Response(200, json={"success": True})

    body = make_api(settings, tokens, handler).post("/Account/search")
    assert body["success"] is True
    assert len(attempts) == 2


def test_persistent_401_raises_auth_error(settings, tokens):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401)

    with pytest.raises(AuthenticationError):
        make_api(settings, tokens, handler).post("/Account/search")


def test_429_backs_off_then_succeeds(settings, tokens, no_sleep):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) <= 2:
            return httpx.Response(429)
        return httpx.Response(200, json={"success": True})

    body = make_api(settings, tokens, handler).post("/History/retrieveBars")
    assert body["success"] is True
    assert no_sleep == [1.0, 2.0]  # exponential backoff


def test_429_honors_retry_after(settings, tokens, no_sleep):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={"success": True})

    make_api(settings, tokens, handler).post("/History/retrieveBars")
    assert no_sleep == [7.0]


def test_429_exhausted_raises_rate_limit_error(settings, tokens):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    with pytest.raises(RateLimitError, match="retrieveBars"):
        make_api(settings, tokens, handler).post("/History/retrieveBars")


def test_error_envelope_raises_api_error(settings, tokens):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"success": False, "errorCode": 8, "errorMessage": "bad contract"}
        )

    with pytest.raises(ApiError, match="errorCode=8"):
        make_api(settings, tokens, handler).post("/Order/place")


def test_429_jitter_only_ever_adds_to_the_wait(settings, tokens, no_sleep, monkeypatch):
    monkeypatch.setattr(http_module.random, "uniform", lambda low, high: high)  # the longest it can be
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "8"})
        if len(attempts) == 2:
            return httpx.Response(429)
        return httpx.Response(200, json={"success": True})

    make_api(settings, tokens, handler).post("/History/retrieveBars")
    assert no_sleep == [10.0, 2.5]  # 8s asked + 25%, then the 2s backoff + 25%; never below what was asked


def test_429_with_a_long_retry_after_raises_instead_of_blocking(settings, tokens, no_sleep):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(429, headers={"Retry-After": "3600"})

    with pytest.raises(RateLimitError, match="waiting 3600s") as caught:
        make_api(settings, tokens, handler).post("/History/retrieveBars")
    assert attempts == [1] and no_sleep == []
    assert caught.value.retry_after == 3600.0 and caught.value.retried is False


@pytest.mark.parametrize("header", ["-5", "0", "inf", "nan", "soon", "Wed, 21 Oct 2026 07:28:00 GMT"])
def test_429_ignores_a_retry_after_it_cannot_use(settings, tokens, no_sleep, header):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": header})
        return httpx.Response(200, json={"success": True})

    make_api(settings, tokens, handler).post("/Contract/search")
    assert no_sleep == [1.0]  # the ordinary backoff


@pytest.mark.parametrize("path", ["/Order/place", "/Order/modify"])
def test_429_never_sends_an_order_again(settings, tokens, no_sleep, path):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(429, headers={"Retry-After": "1"})

    with pytest.raises(RateLimitError, match="was not sent again") as caught:
        make_api(settings, tokens, handler).post(path, {"accountId": 1})
    assert attempts == [1] and no_sleep == []  # one attempt, no wait: it cannot reach the market late
    assert caught.value.retried is False and caught.value.endpoint == path


@pytest.mark.parametrize("path", ["/Order/cancel", "/Position/closeContract"])
def test_429_still_retries_the_way_out(settings, tokens, no_sleep, path):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"success": True})

    assert make_api(settings, tokens, handler).post(path, {"accountId": 1})["success"] is True
    assert len(attempts) == 2 and no_sleep == [1.0]


@pytest.mark.parametrize("path", ["/Position/closeContract", "/Position/partialCloseContract"])
def test_429_retries_a_close_only_briefly(settings, tokens, no_sleep, path):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(429)

    with pytest.raises(RateLimitError, match="retries were exhausted") as caught:
        make_api(settings, tokens, handler).post(path, {"accountId": 1})
    assert no_sleep == [1.0, 2.0] and len(attempts) == 3  # the 4s wait would pass the 5s budget
    assert caught.value.retried is True


def test_429_never_holds_a_close_for_a_long_retry_after(settings, tokens, no_sleep):
    attempts = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        return httpx.Response(429, headers={"Retry-After": "20"})

    with pytest.raises(RateLimitError, match="was not sent again"):
        make_api(settings, tokens, handler).post("/Position/closeContract", {"accountId": 1})
    assert attempts == [1] and no_sleep == []  # it cannot land 20 seconds after the click

    # A cancel names one order, so a late cancel is still the cancel that was asked for.
    attempts.clear()

    def cancel_handler(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "20"})
        return httpx.Response(200, json={"success": True})

    assert make_api(settings, tokens, cancel_handler).post("/Order/cancel", {"orderId": 1})["success"] is True
    assert no_sleep == [20.0]


def test_401_drops_only_the_token_that_was_refused(settings, tokens):
    first = tokens.get_token()
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["Authorization"])
        return httpx.Response(401) if len(seen) == 1 else httpx.Response(200, json={"success": True})

    dropped = []
    plain = tokens.invalidate
    tokens.invalidate = lambda rejected=None: (dropped.append(rejected), plain(rejected))[1]
    make_api(settings, tokens, handler).post("/Account/search")
    assert dropped == [first] and seen[0] == f"Bearer {first}" and len(seen) == 2
