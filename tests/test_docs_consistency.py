"""Regression checks for beginner-facing setup and safety instructions."""

import ast
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_cross_platform_setup_commands_are_consistent():
    readme = read("README.md")
    agents = read("AGENTS.md")
    env_example = read(".env.example")

    # Windows setup calls the venv's Python directly: activating a venv in
    # PowerShell fails for beginners whose execution policy blocks scripts.
    assert r'.\.venv\Scripts\python.exe -m pip install -e ".[dev]"' in readme
    assert "Activate.ps1" not in readme
    assert '.venv/bin/python -m pip install -e ".[dev]"' in readme
    assert "python3 -m venv .venv" in readme
    assert "Copy-Item .env.example .env" in env_example
    assert "pytest -q` must pass" in agents


def test_examples_never_take_the_first_fuzzy_contract_match():
    files = [
        "examples/03_historical_bars.py",
        "examples/04_stream_quotes.py",
        "examples/05_stream_depth.py",
        "examples/08_chart_bars.py",
        "README.md",
        "AGENTS.md",
    ]
    unsafe = re.compile(r"search_contracts\([^\n]+\)\[0\]")
    assert not {path: unsafe.findall(read(path)) for path in files if unsafe.search(read(path))}


def test_beginner_order_example_enforces_preflight():
    source = read("examples/07_place_order_demo.py")
    assert "choose_practice_account(client, args.account_id)" in source
    assert "choose_active_contract(client, args.contract_id)" in source
    assert "args.size <= 0" in source
    assert "require_tick_aligned" in source
    assert source.index("Preflight passed") < source.index("Type 'yes'")


def test_order_example_confirmation_cannot_be_piped():
    source = read("examples/07_place_order_demo.py")
    # Every confirmation goes through the TTY-checked helper, never a bare input().
    assert "input(" not in source
    assert source.count("confirm_typed(") == 2
    # The keyboard check runs before the client is created (before any network call).
    assert source.index('require_interactive("Sending an order")') < source.index("TopstepXClient()")
    assert source.index("confirm_typed(") < source.index("client.place_order(")


def test_readme_lists_every_numbered_example():
    readme = read("README.md")
    numbered = sorted(p.name for p in (ROOT / "examples").glob("[0-9][0-9]_*.py"))
    assert numbered, "no numbered examples found"
    assert [name for name in numbered if f"`{name}`" not in readme] == []


def test_readme_checker_sample_matches_the_checker():
    readme = read("README.md")
    checker = read("examples/00_check_setup.py")
    for fragment in ("is supported", ".env file found at", "Credentials loaded for user", "All checks passed. Try:"):
        assert fragment in checker
        assert fragment in readme


def test_example_output_survives_windows_cp1252_consoles():
    # Piped output on Windows (agent shells, schedulers) is encoded as cp1252;
    # printing a character outside it (an arrow, a check mark) raises mid-run.
    unencodable = []
    for path in sorted((ROOT / "examples").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) in {"print", "input"}:
                for const in ast.walk(node):
                    if isinstance(const, ast.Constant) and isinstance(const.value, str):
                        try:
                            const.value.encode("cp1252")
                        except UnicodeEncodeError:
                            unencodable.append(f"{path.name}:{const.lineno}")
    assert unencodable == []


def test_read_only_recipes_never_send_orders():
    for path in ("examples/08_chart_bars.py", "examples/09_trade_journal.py", "examples/10_risk_monitor.py"):
        source = read(path)
        for call in ("place_order", "cancel_order", "modify_order", "close_position", "partial_close_position"):
            assert call not in source, f"{path} must stay read-only but mentions {call}"
