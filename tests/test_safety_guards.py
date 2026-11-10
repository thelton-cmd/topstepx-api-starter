"""Offline tests for the guards that stand between a beginner and an account.

Covers the typed-confirmation helpers, practice-account selection, tick
alignment, client-side validation of order-changing calls, the API key
staying out of ``repr()``, and timestamp parsing on every supported Python.
"""

import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from topstepx.config import Settings
from topstepx.models import parse_timestamp

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
sys.path.insert(0, str(EXAMPLES))

import _safety  # noqa: E402


class FakeStdin(io.StringIO):
    def __init__(self, text: str, tty: bool):
        super().__init__(text)
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


def account(id, *, simulated, can_trade, name="ACC", balance=50000.0):
    return SimpleNamespace(id=id, name=name, simulated=simulated, can_trade=can_trade, balance=balance)


class FakeClient:
    def __init__(self, accounts):
        self._accounts = accounts

    def search_accounts(self, only_active=True):
        return list(self._accounts)


# -- typed confirmation -------------------------------------------------------


def test_confirmation_is_refused_when_input_is_piped(monkeypatch):
    # `echo yes | python examples/07_...` must never count as the trader typing yes.
    monkeypatch.setattr(sys, "stdin", FakeStdin("yes\n", tty=False))
    with pytest.raises(ValueError, match="type the confirmation yourself"):
        _safety.confirm_typed("Type 'yes': ", "Sending an order")
    with pytest.raises(ValueError, match="Nothing was sent"):
        _safety.require_interactive("Sending an order")


def test_confirmation_is_refused_when_stdin_is_closed(monkeypatch):
    # Windows reports the null device as a TTY; the EOF must still be a refusal.
    monkeypatch.setattr(sys, "stdin", FakeStdin("", tty=True))
    with pytest.raises(ValueError, match="Nothing was sent"):
        _safety.confirm_typed("Type 'yes': ", "Sending an order")


@pytest.mark.parametrize(
    "typed, expected",
    [("yes\n", True), ("  YES \n", True), ("y\n", False), ("\n", False), ("no\n", False), ("yes please\n", False)],
)
def test_only_a_typed_yes_confirms(monkeypatch, capsys, typed, expected):
    monkeypatch.setattr(sys, "stdin", FakeStdin(typed, tty=True))
    assert _safety.confirm_typed("Type 'yes': ", "Sending an order") is expected


# -- practice-account selection ----------------------------------------------


def test_practice_account_rejects_an_account_not_marked_simulated():
    client = FakeClient([account(1, simulated=False, can_trade=True)])
    with pytest.raises(ValueError, match="not marked simulated"):
        _safety.choose_practice_account(client, 1)


@pytest.mark.parametrize("flag", [None, 1, "true"])
def test_practice_account_requires_simulated_to_be_exactly_true(flag):
    client = FakeClient([account(1, simulated=flag, can_trade=True)])
    with pytest.raises(ValueError):
        _safety.choose_practice_account(client, 1)


def test_practice_account_rejects_one_that_cannot_trade():
    client = FakeClient([account(1, simulated=True, can_trade=False)])
    with pytest.raises(ValueError, match="not currently allowed to trade"):
        _safety.choose_practice_account(client, 1)


def test_practice_account_rejects_an_unknown_id():
    client = FakeClient([account(1, simulated=True, can_trade=True)])
    with pytest.raises(ValueError, match="was not found"):
        _safety.choose_practice_account(client, 2)


def test_practice_account_never_falls_back_to_a_funded_account():
    client = FakeClient([account(1, simulated=False, can_trade=True)])
    with pytest.raises(ValueError, match="No active, tradable Practice Account"):
        _safety.choose_practice_account(client)


def test_practice_account_returns_the_only_practice_account():
    practice = account(2, simulated=True, can_trade=True)
    client = FakeClient([account(1, simulated=False, can_trade=True), practice])
    assert _safety.choose_practice_account(client) is practice
    assert _safety.choose_practice_account(client, 2) is practice


def test_several_practice_accounts_do_not_prompt_without_a_keyboard(monkeypatch):
    monkeypatch.setattr(sys, "stdin", FakeStdin("1\n", tty=False))
    client = FakeClient([account(1, simulated=True, can_trade=True), account(2, simulated=True, can_trade=True)])
    with pytest.raises(ValueError, match="--account-id"):
        _safety.choose_practice_account(client)


def test_choose_account_returns_the_requested_or_only_account(monkeypatch):
    funded = account(1, simulated=False, can_trade=True)
    assert _safety.choose_account(FakeClient([funded])) is funded
    assert _safety.choose_account(FakeClient([funded, account(2, simulated=True, can_trade=True)]), 1) is funded
    with pytest.raises(ValueError, match="was not found"):
        _safety.choose_account(FakeClient([funded]), 9)
    with pytest.raises(ValueError, match="No active accounts"):
        _safety.choose_account(FakeClient([]))


# -- tick alignment -----------------------------------------------------------


@pytest.mark.parametrize("price, tick", [(5000.25, 0.25), (5000.0, 0.25), (72.31, 0.01), (0.1 + 0.2, 0.1)])
def test_tick_aligned_prices_pass(price, tick):
    _safety.require_tick_aligned(round(price, 10), tick, "Limit price")


def test_tick_alignment_skips_a_missing_price():
    _safety.require_tick_aligned(None, 0.25, "Limit price")


def test_off_tick_price_is_rejected():
    with pytest.raises(ValueError, match="not aligned"):
        _safety.require_tick_aligned(5000.10, 0.25, "Limit price")


@pytest.mark.parametrize("tick", [None, 0, -0.25])
def test_unusable_tick_size_is_rejected(tick):
    with pytest.raises(ValueError, match="usable tick size"):
        _safety.require_tick_aligned(5000.0, tick, "Limit price")


# -- client-side validation of order-changing calls --------------------------


@pytest.fixture
def client_that_must_not_send(settings, mock_client_factory):
    import httpx

    from topstepx import TopstepXClient

    def handler(request):  # pragma: no cover - reaching here is the failure
        raise AssertionError(f"request was sent: {request.url.path}")

    client = TopstepXClient(settings, transport=httpx.MockTransport(handler))
    client.tokens._http = mock_client_factory(handler)  # login must not be attempted either
    yield client
    client.close()


@pytest.mark.parametrize("order_id", [0, -1, True, "9001", 1.5, None])
def test_cancel_order_rejects_bad_ids_before_sending(client_that_must_not_send, order_id):
    with pytest.raises(ValueError, match="order_id"):
        client_that_must_not_send.cancel_order(123, order_id)


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"size": 0}, "size"),
        ({"size": -5}, "size"),
        ({"size": True}, "size"),
        ({"limit_price": 0}, "limit_price"),
        ({"stop_price": -1.0}, "stop_price"),
        ({"trail_price": float("nan")}, "trail_price"),
        ({"limit_price": float("inf")}, "limit_price"),
    ],
)
def test_modify_order_rejects_bad_values_before_sending(client_that_must_not_send, kwargs, message):
    with pytest.raises(ValueError, match=message):
        client_that_must_not_send.modify_order(123, 9001, **kwargs)


def test_modify_order_rejects_a_bad_order_id(client_that_must_not_send):
    with pytest.raises(ValueError, match="order_id"):
        client_that_must_not_send.modify_order(123, 0, size=1)


@pytest.mark.parametrize("contract_id", ["", "   ", None, 123])
def test_close_position_rejects_a_missing_contract(client_that_must_not_send, contract_id):
    with pytest.raises(ValueError, match="contract_id"):
        client_that_must_not_send.close_position(123, contract_id)
    with pytest.raises(ValueError, match="contract_id"):
        client_that_must_not_send.partial_close_position(123, contract_id, 1)


@pytest.mark.parametrize("size", [0, -1, True, 1.0, None])
def test_partial_close_rejects_bad_sizes_before_sending(client_that_must_not_send, size):
    with pytest.raises(ValueError, match="size"):
        client_that_must_not_send.partial_close_position(123, "CON.F.US.EP.Z26", size)


# -- secrets ------------------------------------------------------------------


def test_settings_repr_never_shows_the_api_key():
    settings = Settings(username="tester", api_key="super-secret-key-123")
    assert "super-secret-key-123" not in repr(settings)
    assert "super-secret-key-123" not in str(settings)
    assert "tester" in repr(settings)
    assert settings.api_key == "super-secret-key-123"


# -- timestamps ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text, microsecond",
    [
        ("2026-06-12T13:30:00+00:00", 0),
        ("2026-06-12T13:30:00Z", 0),
        ("2026-06-12T13:30:00.5+00:00", 500000),
        ("2026-06-12T13:30:00.12+00:00", 120000),
        ("2026-06-12T13:30:00.123+00:00", 123000),
        ("2026-06-12T13:30:00.12345+00:00", 123450),
        ("2026-06-12T13:30:00.123456+00:00", 123456),
        ("2026-06-12T13:30:00.1234567+00:00", 123456),
        ("2026-06-12T13:30:00.1234567Z", 123456),
    ],
)
def test_timestamps_with_any_fraction_length_parse(text, microsecond):
    # Python 3.10's fromisoformat only reads 3 or 6 fractional digits; the
    # gateway sends other lengths, and a silent None drops fills and bars.
    parsed = parse_timestamp(text)
    assert parsed == datetime(2026, 6, 12, 13, 30, 0, microsecond, tzinfo=timezone.utc)


def test_timestamp_keeps_its_utc_offset():
    parsed = parse_timestamp("2026-06-12T08:30:00.1234567-05:00")
    assert parsed.utcoffset() == timedelta(hours=-5)
    assert parsed.astimezone(timezone.utc).hour == 13


@pytest.mark.parametrize("value", [None, "", "not a time", "2026-13-45T99:00:00Z"])
def test_unreadable_timestamps_return_none(value):
    assert parse_timestamp(value) is None
