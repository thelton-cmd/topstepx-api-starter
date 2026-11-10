"""Example 01 — authenticate and inspect your session token.

The kit logs in for you in every other example; this one shows what
happens behind the scenes: your username + API key are swapped for a
session token (a temporary pass, good for about 24 hours). The kit attaches
it to every request so TopstepX knows it is you. Read-only.

    python examples/01_authenticate.py
"""

import sys

from topstepx import TokenManager, TopstepXError, load_settings


# ── [login] Log in: your API key in, a session token out ──────────────
def main() -> None:
    settings = load_settings()
    tokens = TokenManager(settings)

    token = tokens.get_token()  # logs in on first call

    # ── [inspect] Look at what came back ────────────────────────────
    print(f"Logged in as : {settings.username}")
    print(f"Token        : {token[:20]}... ({len(token)} chars, masked)")
    print(f"Expires      : {tokens.expires_at}")
    print()
    print("TokenManager refreshes this automatically ~30 min before expiry,")
    print("so you never need to handle tokens yourself.")


# ── [errors] If something goes wrong ──────────────────────────────────
if __name__ == "__main__":
    try:
        main()
    except TopstepXError as exc:
        print(f"Error: {exc}")
        sys.exit(1)
