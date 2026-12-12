"""Example 03 — fetch historical bars (OHLCV).

Downloads past price bars (open, high, low, close, volume) for one
contract: the last 2 hours of 5-minute bars, times in UTC. Read-only.

History is for the past: ask for it once, then keep it current from the
live stream (examples 04 and 05) instead of asking again every few seconds.
Repeated history requests are the costly kind for the API, and they have
their own limit: 50 requests every 30 seconds (everything else: 200 every
60 seconds), at most 20,000 bars per request. The local dashboard shows the
pattern: one request per contract, then candles built from live trades and
quotes (DashboardState.apply_bar_tick in dashboard/state.py).

    python examples/03_historical_bars.py                      # choose an active "ES" match
    python examples/03_historical_bars.py CON.F.US.EP.Z26      # specific contract
"""

import sys
from datetime import datetime, timedelta, timezone

from topstepx import BarUnit, TopstepXClient, TopstepXError
from _safety import choose_active_contract


# ── [find-contract] Pick a contract ─────────────────────────────────
def main() -> None:
    with TopstepXClient() as client:
        contract = choose_active_contract(client, sys.argv[1] if len(sys.argv) > 1 else "ES")
        contract_id = contract.id
        print(f"Using {contract.name} ({contract_id})\n")

        # ── [request-bars] Ask for two hours of 5-minute bars ───────
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=2)
        bars = client.get_bars(
            contract_id,
            start=start,
            end=end,
            unit=BarUnit.MINUTE,
            unit_number=5,
            limit=100,
        )

    # ── [print-bars] Print the table ────────────────────────────────
    if not bars:
        print("No bars returned - the market may be closed for this window.")
        return

    print(f"{len(bars)} x 5-minute bars for {contract_id}:\n")
    print(f"{'TIME (UTC)':<22} {'OPEN':>10} {'HIGH':>10} {'LOW':>10} {'CLOSE':>10} {'VOL':>8}")
    print("-" * 76)
    for bar in bars:
        t = bar.time.strftime("%Y-%m-%d %H:%M") if bar.time else "?"
        print(f"{t:<22} {bar.open:>10.2f} {bar.high:>10.2f} {bar.low:>10.2f} {bar.close:>10.2f} {bar.volume:>8.0f}")


# ── [errors] If something goes wrong ──────────────────────────────────
if __name__ == "__main__":
    try:
        main()
    except TopstepXError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
    except ValueError as exc:
        print(f"Cannot continue: {exc}")
        sys.exit(1)
