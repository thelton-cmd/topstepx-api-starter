# TopstepX API Starter Kit (Python)

> **Unofficial project.** This kit is not a Topstep product. It is not supported, endorsed, or
> maintained by Topstep, and Topstep support cannot help with it. The names Topstep and TopstepX
> appear here only to say which API this code talks to. Questions and bugs go to this
> repository's Issues page.

Get live futures prices from your TopstepX account onto your screen in about 10 minutes once you
have your API key. Then build your own charts, trade journal, or risk alerts on top. The hard
parts (logging in, fetching data, keeping a live price stream connected) are already done for you.

This is what the first live example looks like when it runs:

```text
python examples/04_stream_quotes.py
Streaming quotes for CON.F.US.EP.Z26 - Ctrl+C to stop

[connected]
CON.F.US.EP.Z26  bid    5301.00   ask    5301.25   last    5301.25
CON.F.US.EP.Z26  bid    5301.00   ask    5301.25   last    5301.00
CON.F.US.EP.Z26  bid    5300.75   ask    5301.00   last    5301.00
...
```

If the market is closed you will see `[connected]` and then nothing. That is normal. Try again
during market hours. (On a Mac, "Ctrl+C" really is the Control key plus C, not Command.)

## What you need before you start

1. **A TopstepX account with API access.** API access is a separately billed add-on called
   *ProjectX API Access*. Follow the [official steps](https://help.topstep.com/en/articles/11187768-topstepx-api-access)
   to link TopstepX to ProjectX, activate the add-on, and generate your API key
   (TopstepX → Settings → API Access).
2. **A Practice Account.** This is a simulated account with fake money. It is the safe place to
   try things. Activate the free Practice Account that comes with an active Trading Combine
   (Topstep Dashboard → Accounts → Add-ons). It is not available with only an Express Funded
   Account. There is no separate test server, so example 07 (which sends an order) and example
   06 (which watches your account's events) only work on a Practice Account.
3. **An AI coding assistant on your computer (recommended).** [Claude Code](https://code.claude.com/docs/en/overview)
   or [Codex](https://developers.openai.com/codex) are programs you install on your own computer.
   You type plain-English requests, and they run the commands for you. If you would rather do the
   setup yourself, see "Set it up by hand" below.
4. **Git.** Git is the tool that downloads this kit. Windows: open PowerShell and run
   `winget install -e --id Git.Git`. Mac: type `git` in Terminal and it offers to install itself.
   Your AI assistant can do this for you if you ask.
5. **Python 3.10 or newer** ([download](https://www.python.org/downloads/)). If you use the
   one-prompt setup below, the assistant checks this for you and installs it if needed.

## Set it up with one prompt (Claude Code or Codex)

Open Claude Code or Codex **on your own computer** in the folder where you keep projects, and
paste the prompt below. Run it on your own computer, not on a website version (Claude on the
web, Codex cloud, or a rented server). Topstep's Terms of Use require that trading activity come
from your personal device, and VPNs, VPSs, and remote servers are prohibited.

```text
Set up the TopstepX API starter kit for me. Clone https://github.com/thelton-cmd/topstepx-api-starter.git, open the folder, read AGENTS.md, and follow its "First-time setup" steps. Tell me when I need to do something myself, and never ask me to paste my API key into this chat.
```

**What to expect.** The assistant asks your permission before running commands. Say yes.
Installing takes a minute or two and prints a lot of text. That is normal. Partway through, it
asks you to open a file called `.env` and type your TopstepX username and API key into it, then
tell it you are done. It never needs you to paste the key into the chat. At the end it runs the
setup checker, which prints a list of `[OK]` lines, fetches some recent price bars, streams
live prices for about 20 seconds, and opens the local dashboard in your browser. The whole thing
takes about 10 minutes.

After that, describe what you want to build in plain English, for example:

- *"Chart the last week of NQ 15-minute bars."* (starts from example 08)
- *"Add a notes column to my trade journal and group it by contract."* (example 09)
- *"Send me a Discord message when my practice account's loss for the day reaches a limit I choose."* (example 10)

[`AGENTS.md`](AGENTS.md) holds the ground rules the assistant follows: your API key stays in
`.env`, no order is sent unless you ask for that specific action, and trading logic always comes
from you.

## Set it up by hand

First open a terminal. Windows: press Start, type `PowerShell`, press Enter. Mac: open Terminal
(Applications → Utilities). Then paste these lines one at a time, pressing Enter after each.

**Windows PowerShell**

```powershell
git clone https://github.com/thelton-cmd/topstepx-api-starter.git
cd topstepx-api-starter
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
notepad .env
.\.venv\Scripts\python.exe examples\00_check_setup.py
.\.venv\Scripts\python.exe examples\04_stream_quotes.py
```

If `python` opens the Microsoft Store instead of running, install Python from
[python.org](https://www.python.org/downloads/), tick **"Add python.exe to PATH"** in the
installer, then open a new PowerShell window and start again from the third line.

**macOS / Linux**

```bash
git clone https://github.com/thelton-cmd/topstepx-api-starter.git
cd topstepx-api-starter
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cp .env.example .env
open -e .env
.venv/bin/python examples/00_check_setup.py
.venv/bin/python examples/04_stream_quotes.py
```

What each step does:

- The first two lines download the kit and move into its folder.
- The third line creates a private copy of Python just for this kit (a "virtual environment",
  stored in a folder called `.venv`). The fourth line installs the kit into it. This prints a lot
  of text and ends with a line starting `Successfully installed`.
- `notepad .env` (or `open -e .env` on a Mac) opens a small text file. Replace
  `your_topstepx_username` with your TopstepX login username (not your email address) and `your_api_key_here` with your
  key. No quotes, no spaces around the `=`. Save and close the file.
- The setup checker prints one line per check. Success looks like this:

  ```text
  [OK]   Python 3.12.10 is supported
  [OK]   .env file found at C:\...\topstepx-api-starter\.env
  [OK]   Credentials loaded for user 'your_username'
  [OK]   api.topstepx.com is reachable
  [OK]   Login succeeded - token valid until 2026-11-11 ...
  [OK]   2 active account(s), 1 tradable Practice Account(s)

  All checks passed. Try:  python examples/04_stream_quotes.py
  ```

  Any `[FAIL]` line says what to fix. Fix it and run the checker again.
- The last line streams live prices. Press Ctrl+C to stop.

Always run the examples with the kit's own Python (`.\.venv\Scripts\python.exe` on Windows,
`.venv/bin/python` on Mac). If you see `ModuleNotFoundError: No module named 'topstepx'`, you
ran plain `python` instead.

## Examples tour

### Learn the API (00–07)

Work through them in order. Each one is short, heavily commented, and runs on its own.

| Example | What it shows |
|---|---|
| `00_check_setup.py` | Checks your setup: `.env`, credentials, internet, login, and which accounts the API can see |
| `01_authenticate.py` | How logging in with your API key works, and the temporary session pass the kit gets back |
| `02_search_contracts.py` | Find contract IDs (ES, NQ, CL, ...), or list everything with `--all` |
| `03_historical_bars.py` | Download past price bars (open, high, low, close, volume) |
| `04_stream_quotes.py` | ★ Live prices as they change |
| `05_stream_depth.py` | Live market depth (the order book) and individual trades |
| `06_user_events.py` | Your own account, order, position, and trade events as they happen |
| `07_place_order_demo.py` | How the order API works: place → list → cancel, with every detail typed by you and a confirm prompt |

### Build a tool (08–10)

Starting points for your own tools. All three are **read-only**: they never send orders.

| Example | What it builds |
|---|---|
| `08_chart_bars.py` | **Charting:** past price bars → an interactive candlestick and volume chart in your browser ([TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts)) |
| `09_trade_journal.py` | **Journaling:** your fills → a CSV file you can open in Excel, plus a per-day summary of fills, P&L (profit and loss), fees, and commissions |
| `10_risk_monitor.py` | **Risk:** live open contracts and P&L, with alerts at limits *you* set (`--max-loss`, `--max-contracts`) |

```bash
python examples/08_chart_bars.py NQ --unit minute --unit-number 15 --bars 500
python examples/09_trade_journal.py --days 30
python examples/10_risk_monitor.py --max-loss YOUR_AMOUNT --max-contracts YOUR_COUNT
```

Run these with the kit's own Python: replace `python` with `.\.venv\Scripts\python.exe` on
Windows or `.venv/bin/python` on a Mac. The chart numbers only show how the command is written,
and the words in capitals are placeholders. There are no suggested limits: you choose every
value. Charts land in `charts/` and journals in `journal/`. Both folders hold your
personal data, so the kit is set up to never upload them if you share your code.

### Local dashboard (`python -m dashboard`)

A local web app on your own computer at `http://127.0.0.1:8765` (the setup prompt starts it for
you). It shows, for the account you pick from a dropdown:

- a candlestick + volume chart per watched contract (1500 five-minute bars by default) with a
  bar-size control (any number of seconds, minutes, hours or days, plus 1m/5m/15m/1h/1D buttons),
  a history count up to 5000 bars per load (scroll left and older bars load on demand, up to
  20,000), and an Indicators menu with EMA, VWAP and Supertrend overlays you can turn on and configure
  (none is drawn until you do). History is requested once per contract; after that the candles are
  built from the live stream, so the chart never polls the API
- a live tick stream (tape) and a DOM you can trade from: click a bid size to buy or an ask size
  to sell at that price, see your working orders and position on the ladder (click an order to
  cancel), plus session volume at each price
- open positions with unrealized P&L, open orders, today's fills, and P&L tiles
- your fills plotted on the chart, with working orders and your position drawn as price lines
- an order ticket that places orders, cancels open orders and closes positions **only on a Practice
  Account** (the API marks it `simulated`). You choose how to confirm in Settings: review and
  type `yes` (default), review and click Send, or one-click

```bash
python -m dashboard                                   # watch ES NQ GC CL + MES MNQ MGC MCL, pick an account
python -m dashboard --account-id 123 --watch ES NQ CL
python -m dashboard --unit minute --unit-number 15 --bars 2000 --port 8080   # starting chart timeframe
```

As above, use the kit's own Python in place of `python`. Press Ctrl+C in the terminal to stop it.
Funded/live accounts are read-only in the dashboard. The page is only reachable from this
computer, and anything that sends, cancels or saves needs a token the page carries. The
indicators draw with the parameters you choose; nothing here is a signal or a recommendation. The
module contract lives in `dashboard/ARCHITECTURE.md`; offline tests in `tests/test_dashboard_*.py`.

#### Features

Everything below is a plug-in module (`dashboard/features/`), loaded automatically; start with
`--features none` to turn them all off or `--features apilog,alerts` to pick. Each has a short guide
in [`docs/features/`](docs/features/README.md).

| Feature | What you get |
|---|---|
| **API calls** (`apilog`) | The exact REST request and response, or hub message, behind what the dashboard just did, with secrets redacted and copy-as-curl / copy-as-Python snippets. Every click is a lesson in the API. |
| **Brackets, Flatten, Cancel all, hotkeys** (`trading_tools`) | Attach a stop and target in ticks you set; Flatten all and Cancel all buttons with an itemised review; optional keyboard shortcuts, off by default. Practice Account only, like everything that sends. |
| **Indicator plugins + volume profile** (`indicators`) | Drop a Python file in `dashboard/indicators_ext/` and it appears in the Indicators menu with its parameters; ships SMA, Bollinger, RSI, ATR, Donchian; session and visible-range volume profiles on the chart. A plugin is a program that runs with your API key, so only add files you wrote or have read. |
| **Pine Script to Python** (`pine`) | Paste a Pine Script v5 indicator, get a Python plugin for the chart. Also `python -m tools.pine2py script.pine -o dashboard/indicators_ext/name.py`. Indicators only; order logic is not converted. |
| **Record and replay** (`replay`) | `--record file.ndjson.gz` saves the live stream; `--replay file --speed 10` plays it back into the whole dashboard with transport controls. Order entry is disabled while replaying. |
| **Alerts and guardrails** (`alerts`) | Price alerts you set (Alt+click the chart), fill notifications, sound and desktop notifications, and your own daily loss and contract limits that pause new orders on this dashboard (cancel, close and flatten stay available). |
| **Journal and session stats** (`journal`) | Fills paired into round trips, per-day and per-contract statistics, a weekday x hour heatmap, MFE/MAE from 1-minute bars, CSV export. Approximations from API data. |
| **Prompt recipes** (`recipes`) | 25 copy-paste prompts for Claude Code that extend this dashboard and kit: charts, exports, alerts with your numbers, layout, API learning. |

---

**The rest of this page is for people who want to change the code. You can stop here.**

## Module map: swap or extend any piece

| Module | Responsibility |
|---|---|
| `topstepx/config.py` | Loads credentials from `.env` / environment |
| `topstepx/auth.py` | `TokenManager`: login, auto-refresh ~30 min before expiry |
| `topstepx/http.py` | REST transport: Bearer auth, 401 re-login, 429 backoff |
| `topstepx/client.py` | `TopstepXClient`: every REST endpoint (contracts, bars, accounts, orders, positions, trades) |
| `topstepx/models.py` | Dataclasses for all payloads (`raw` dict always preserved) |
| `topstepx/enums.py` | `OrderType`, `OrderSide`, `OrderStatus`, `PositionType`, `BarUnit` integer codes |
| `topstepx/realtime/base.py` | SignalR plumbing: auto-reconnect **and auto-resubscribe** |
| `topstepx/realtime/market.py` | `MarketHub`: quotes, trades, depth |
| `topstepx/realtime/user.py` | `UserHub`: account, order, position, trade events |
| `dashboard/` | The local web dashboard: `state.py`, `indicators.py`, `orders.py`, `server.py`, `app.py`, `static/` |

Adding a REST endpoint is ~5 lines in `client.py`. Adding a hub event is a parser + callback list in `market.py`/`user.py`. Want Pydantic validation? Swap the dataclasses in `models.py`. Nothing else changes.

## Building on top

```python
import asyncio
from topstepx import TopstepXClient, MarketHub

async def main():
    client = TopstepXClient()                 # reads .env, handles tokens
    contract = client.get_contract("CON.F.US.ENQ.Z26")   # example ID; get a current one from example 02
    if contract.active_contract is not True:
        raise RuntimeError("Choose an active contract with example 02")

    hub = MarketHub(client.tokens)
    hub.on_quote(lambda cid, q: print(cid, q.best_bid, q.best_ask))   # sync or async callbacks both work
    await hub.start()
    await hub.subscribe_quotes(contract.id)
    await asyncio.Event().wait()              # stream forever

asyncio.run(main())
```

Reconnects, token refresh, and resubscription all happen automatically, so your callback just keeps receiving data.
The stream does not resend what happened while the connection was down, so after a reconnect
(`hub.on_connection_change`) ask the API for the current state again; example 10 shows how.

## Troubleshooting

| What you see | Likely cause / fix |
|---|---|
| Login rejected (`AuthenticationError` / 401) | Wrong or revoked API key, or `.env` not found or misnamed. Run `examples/00_check_setup.py`. Regenerate the key in TopstepX → Settings → API Access. |
| Too many requests (`RateLimitError` / 429) | History/retrieveBars allows 50 requests per 30s (all other endpoints: 200 per 60s). The kit waits and retries automatically. If you still hit this, stop asking for history in a loop: fetch it once, then keep it current from the live stream (`MarketHub`, examples 04 and 05), the way the dashboard does. |
| Stream connects but prints nothing | The market is probably closed, or the contract ID is wrong (check it with `examples/02_search_contracts.py`). |
| "Contract ... is not active" | Futures expire. Run `examples/02_search_contracts.py ES` and use the contract marked active. |
| "matched several active contracts" | Pass an exact contract ID (for example `CON.F.US.EP.Z26`) so the script doesn't have to ask. |
| Live prices keep dropping and reconnecting | Brief drops heal themselves: reconnect and resubscribe are built in. If it never stays connected, check your firewall for `rtc.topstepx.com`. |
| `ModuleNotFoundError: No module named 'topstepx'` | You ran plain `python`. Use the kit's own Python: `.\.venv\Scripts\python.exe` (Windows) or `.venv/bin/python` (Mac). |
| Rare Windows errors mentioning `asyncio` | Ask your assistant to add `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` just above `asyncio.run(...)`. |

## Running the tests

```bash
.\.venv\Scripts\python.exe -m pytest -q     # Windows
.venv/bin/python -m pytest -q               # macOS / Linux
```

The suite runs entirely offline (mocked transports), so no credentials are needed. The install
step above already included the test tools.

## Compliance note

This kit and its examples demonstrate **API mechanics only**: how to authenticate, fetch data, stream events, and submit requests with parameters you supply. Nothing in this repository is trading advice, a trading signal, or a recommendation to enter or exit any position. The risk monitor's numbers are an approximation built from API data. Topstep's account rules are enforced by Topstep.

## License

MIT. See [LICENSE](LICENSE).

The dashboard bundles [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts)
5.2.1 (Apache License 2.0; see `dashboard/static/vendor/LICENSE-lightweight-charts.txt`). The
TradingView logo shown on the chart is part of that library's attribution requirement.
