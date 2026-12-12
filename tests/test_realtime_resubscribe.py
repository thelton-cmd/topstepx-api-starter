"""Hub logic tests using a fake SignalR connection — no network needed."""

import asyncio
import logging

import pytest

import topstepx.realtime.base as base_module
from topstepx.exceptions import TopstepXError
from topstepx.realtime.market import MarketHub

from .fixtures import payloads


class FakeSignalRClient:
    """Stands in for pysignalr.client.SignalRClient."""

    def __init__(self, url, **kwargs):
        self.url = url
        self.handlers: dict[str, object] = {}
        self.sent: list[tuple[str, list]] = []

    def on(self, event, handler):
        self.handlers[event] = handler

    def on_open(self, cb):
        self._open_cb = cb

    def on_close(self, cb):
        self._close_cb = cb

    def on_error(self, cb):
        self._error_cb = cb

    async def send(self, method, args):
        self.sent.append((method, args))

    async def run(self):
        await asyncio.Event().wait()


class FakeTokens:
    def get_token(self):
        return "fake-token"


class RotatingTokens:
    """Hands out a new token on every call, like TokenManager after a refresh."""

    def __init__(self):
        self.calls = 0

    def get_token(self):
        self.calls += 1
        return f"token-{self.calls}"


@pytest.fixture
def hub(monkeypatch) -> MarketHub:
    monkeypatch.setattr(base_module, "SignalRClient", FakeSignalRClient)
    hub = MarketHub(FakeTokens())
    hub._client = hub._build_client(FakeTokens().get_token())  # what each connection attempt does
    return hub


def fake_client(hub) -> FakeSignalRClient:
    return hub._client


async def test_subscribe_while_disconnected_only_records(hub):
    await hub.subscribe_quotes("CON.A")
    assert fake_client(hub).sent == []  # nothing sent yet
    assert ("SubscribeContractQuotes", ("CON.A",)) in hub._subscriptions


async def test_on_open_replays_all_subscriptions(hub):
    await hub.subscribe_quotes("CON.A")
    await hub.subscribe_depth("CON.B")

    await hub._on_open()  # simulates (re)connect

    assert hub.connected
    assert sorted(fake_client(hub).sent) == [
        ("SubscribeContractMarketDepth", ["CON.B"]),
        ("SubscribeContractQuotes", ["CON.A"]),
    ]


async def test_reconnect_resubscribes_again(hub):
    await hub.subscribe_quotes("CON.A")
    await hub._on_open()
    await hub._on_close()
    assert not hub.connected
    await hub._on_open()  # reconnect

    sends = [s for s in fake_client(hub).sent if s == ("SubscribeContractQuotes", ["CON.A"])]
    assert len(sends) == 2


async def test_unsubscribe_removes_from_registry(hub):
    await hub._on_open()
    await hub.subscribe_quotes("CON.A")
    await hub.unsubscribe_quotes("CON.A")

    assert hub._subscriptions == set()
    assert ("UnsubscribeContractQuotes", ["CON.A"]) in fake_client(hub).sent


async def test_quote_event_dispatches_sync_and_async_callbacks(hub):
    received = []

    def sync_cb(contract_id, quote):
        received.append(("sync", contract_id, quote.best_bid))

    async def async_cb(contract_id, quote):
        received.append(("async", contract_id, quote.best_ask))

    hub.on_quote(sync_cb)
    hub.on_quote(async_cb)

    handler = fake_client(hub).handlers["GatewayQuote"]
    await handler(["CON.A", payloads.QUOTE])

    assert ("sync", "CON.A", 5301.0) in received
    assert ("async", "CON.A", 5301.25) in received


async def test_callback_exception_does_not_kill_dispatch(hub):
    received = []

    def bad_cb(contract_id, quote):
        raise RuntimeError("user bug")

    hub.on_quote(bad_cb)
    hub.on_quote(lambda cid, q: received.append(cid))

    handler = fake_client(hub).handlers["GatewayQuote"]
    await handler(["CON.A", payloads.QUOTE])  # must not raise

    assert received == ["CON.A"]


async def test_malformed_payload_does_not_raise(hub):
    handler = fake_client(hub).handlers["GatewayQuote"]
    await handler([])  # missing args entirely — logged, not raised


async def test_client_url_carries_current_token(hub):
    assert fake_client(hub).url == "wss://rtc.topstepx.com/hubs/market?access_token=fake-token"
    assert "GatewayQuote" in fake_client(hub).handlers


async def test_failed_connection_retries_with_fresh_client_and_token(monkeypatch):
    attempts = []

    class FlakyClient(FakeSignalRClient):
        async def run(self):
            attempts.append(self.url)
            if len(attempts) == 1:
                raise RuntimeError("negotiation rejected: HTTP 401")
            await self._open_cb()
            await asyncio.Event().wait()

    monkeypatch.setattr(base_module, "SignalRClient", FlakyClient)
    monkeypatch.setattr(base_module, "RECONNECT_MIN_DELAY", 0)
    hub = MarketHub(RotatingTokens())
    await hub.subscribe_quotes("CON.A")

    await hub.start()
    try:
        assert hub.connected
        assert [url.rsplit("=", 1)[1] for url in attempts] == ["token-1", "token-2"]
        assert ("SubscribeContractQuotes", ["CON.A"]) in hub._client.sent
    finally:
        await hub.stop()


async def test_start_timeout_reports_last_error(monkeypatch):
    class RejectedClient(FakeSignalRClient):
        async def run(self):
            raise RuntimeError("negotiation rejected: HTTP 401")

    monkeypatch.setattr(base_module, "SignalRClient", RejectedClient)
    monkeypatch.setattr(base_module, "CONNECT_TIMEOUT", 0.2)
    monkeypatch.setattr(base_module, "RECONNECT_MIN_DELAY", 0.01)
    hub = MarketHub(FakeTokens())

    with pytest.raises(TopstepXError, match="last error: negotiation rejected: HTTP 401"):
        await hub.start()
    assert hub._run_task is None


async def test_duplicate_close_notifies_once(hub):
    changes = []
    hub.on_connection_change(changes.append)

    await hub._on_open()
    await hub._on_close()  # pysignalr: connected -> reconnecting
    await hub._on_close()  # then reconnecting -> disconnected

    assert changes == [True, False]


def test_pysignalr_logs_redact_token(caplog):
    caplog.set_level(logging.INFO, logger="pysignalr.transport")
    logging.getLogger("pysignalr.transport").info(
        "Performing negotiation, URL: `%s`", "https://rtc.example/hubs/market/negotiate?access_token=abc.def.ghi"
    )
    assert "abc.def.ghi" not in caplog.text
    assert "access_token=<redacted>" in caplog.text


async def test_token_is_fetched_off_the_event_loop(monkeypatch):
    import threading

    monkeypatch.setattr(base_module, "SignalRClient", FakeSignalRClient)
    on_loop_thread = []

    class SlowTokens:
        def get_token(self):  # the real one may log in over HTTP here
            on_loop_thread.append(threading.current_thread() is threading.main_thread())
            return "fresh"

    client = await MarketHub(SlowTokens())._new_client()
    assert on_loop_thread == [False]
    assert client.url.endswith("access_token=fresh")


async def test_a_token_the_hub_rejects_is_dropped_so_the_next_attempt_logs_in_again(monkeypatch):
    attempts = []

    class Tokens:
        def __init__(self):
            self.token, self.rejected = "revoked", []

        def get_token(self):
            return self.token

        def invalidate(self, rejected=None):
            self.rejected.append(rejected)
            self.token = "new-login"

    class StrictClient(FakeSignalRClient):
        async def run(self):
            attempts.append(self.url.rsplit("=", 1)[1])
            if self.url.endswith("revoked"):
                raise base_module.AuthorizationError()  # what pysignalr raises for a 401 negotiate
            await self._open_cb()
            await asyncio.Event().wait()

    monkeypatch.setattr(base_module, "SignalRClient", StrictClient)
    monkeypatch.setattr(base_module, "RECONNECT_MIN_DELAY", 0)
    tokens = Tokens()
    hub = MarketHub(tokens)

    await hub.start()
    try:
        assert attempts == ["revoked", "new-login"]
        assert tokens.rejected == ["revoked"]  # it names the token that was refused
    finally:
        await hub.stop()


async def test_reconnect_waits_are_jittered_inside_the_backoff(monkeypatch):
    waits = []
    real_sleep = asyncio.sleep

    class DownClient(FakeSignalRClient):
        async def run(self):
            raise RuntimeError("network down")

    async def fake_sleep(delay):
        waits.append(delay)
        if len(waits) == 7:
            raise asyncio.CancelledError
        await real_sleep(0)

    monkeypatch.setattr(base_module, "SignalRClient", DownClient)
    monkeypatch.setattr(base_module.asyncio, "sleep", fake_sleep)
    hub = MarketHub(FakeTokens())  # no invalidate(): an ordinary failure must not touch the token

    with pytest.raises(asyncio.CancelledError):
        await hub._run_forever()
    backoff = [1, 2, 4, 8, 16, 30, 30]
    assert all(cap / 2 <= wait <= cap for wait, cap in zip(waits, backoff)), waits
    assert len(set(waits)) > 1


async def test_unsubscribe_during_a_replay_is_not_brought_back(hub):
    await hub.subscribe_quotes("CON.A")
    await hub.subscribe_quotes("CON.B")
    client = fake_client(hub)
    plain_send = client.send

    async def send(method, args):
        await plain_send(method, args)
        if method == "SubscribeContractQuotes" and len(client.sent) == 1:
            # While the first resubscribe is in flight, the other contract is dropped
            # (the dashboard changing focus, for example).
            await hub.unsubscribe_quotes("CON.B" if args == ["CON.A"] else "CON.A")

    client.send = send
    await hub._on_open()

    subscribed = [args[0] for method, args in client.sent if method == "SubscribeContractQuotes"]
    assert len(subscribed) == 1
    assert hub._subscriptions == {("SubscribeContractQuotes", (subscribed[0],))}


async def test_a_send_that_fails_as_the_connection_drops_is_left_for_the_reconnect(hub):
    await hub._on_open()
    client = fake_client(hub)
    plain_send = client.send

    async def closed(method, args):
        raise RuntimeError("Connection is closed")

    client.send = closed
    await hub.subscribe_quotes("CON.A")  # must not raise: the registry has it
    assert ("SubscribeContractQuotes", ("CON.A",)) in hub._subscriptions

    client.send = plain_send
    await hub._on_close()
    await hub._on_open()  # the reconnect sends it
    assert ("SubscribeContractQuotes", ["CON.A"]) in client.sent

    client.send = closed
    await hub.unsubscribe_quotes("CON.A")  # must not raise either
    assert hub._subscriptions == set()


async def test_a_hub_that_keeps_refusing_forces_only_one_login_per_outage(monkeypatch):
    logins = []
    waits = []
    real_sleep = asyncio.sleep

    class Tokens:
        def get_token(self):
            return f"token-{len(logins)}"

        def invalidate(self, rejected=None):
            logins.append(rejected)

    class RefusingClient(FakeSignalRClient):
        async def run(self):
            raise base_module.AuthorizationError()

    async def fake_sleep(delay):
        waits.append(delay)
        if len(waits) == 5:
            raise asyncio.CancelledError
        await real_sleep(0)

    monkeypatch.setattr(base_module, "SignalRClient", RefusingClient)
    monkeypatch.setattr(base_module.asyncio, "sleep", fake_sleep)
    hub = MarketHub(Tokens())

    with pytest.raises(asyncio.CancelledError):
        await hub._run_forever()
    assert logins == ["token-0"]  # five refusals, one forced login: REST shares this token

    hub._client = hub._build_client("token-1")
    await hub._on_open()  # connected again: the next outage may force a login once more
    assert hub._relogin_tried is False
