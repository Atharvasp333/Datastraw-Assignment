"""Check each service with a call that costs little or nothing. Prints OK or FAIL per service.

Key values are never printed. Failures show only the service, the missing
variable name, or the HTTP status code.

Usage (from the agent folder):  python scripts/check_keys.py
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Callable
from urllib.parse import quote

import httpx

from aura_agent.config import ConfigError, require

TIMEOUT = 15.0


def _http(response: httpx.Response) -> str:
    if response.is_success:
        return "OK"
    return f"FAIL (HTTP {response.status_code})"


def check_livekit() -> str:
    # Listing rooms is a free admin call that needs a valid key and secret.
    from livekit import api

    env = require(["LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"])

    async def run() -> None:
        async with api.LiveKitAPI(
            env["LIVEKIT_URL"], env["LIVEKIT_API_KEY"], env["LIVEKIT_API_SECRET"]
        ) as lk:
            await lk.room.list_rooms(api.ListRoomsRequest())

    asyncio.run(run())
    return "OK"


def check_deepgram() -> str:
    # Listing projects is free.
    key = require(["DEEPGRAM_API_KEY"])["DEEPGRAM_API_KEY"]
    r = httpx.get(
        "https://api.deepgram.com/v1/projects",
        headers={"Authorization": f"Token {key}"},
        timeout=TIMEOUT,
    )
    return _http(r)


def check_google() -> str:
    # Looking up the configured model is free and also catches a wrong LLM_MODEL.
    # If LLM_MODEL is a Sarvam model, only the Google key itself is checked.
    env = require(["GOOGLE_API_KEY", "LLM_MODEL"])
    model = env["LLM_MODEL"].removeprefix("models/")
    uses_sarvam = model.lower().startswith("sarvam")
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models"
        if uses_sarvam
        else f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='')}"
    )
    r = httpx.get(
        url,
        params={"pageSize": 1} if uses_sarvam else None,
        headers={"x-goog-api-key": env["GOOGLE_API_KEY"]},
        timeout=TIMEOUT,
    )
    if r.status_code == 404:
        return "FAIL (key accepted but LLM_MODEL not found)"
    return _http(r)

def check_sarvam() -> str:
    # Language identification on two characters. No free listing endpoint exists.
    key = require(["SARVAM_API_KEY"])["SARVAM_API_KEY"]
    r = httpx.post(
        "https://api.sarvam.ai/text-lid",
        headers={"api-subscription-key": key},
        json={"input": "hi"},
        timeout=TIMEOUT,
    )
    return _http(r)


def check_cartesia() -> str:
    # Listing one voice is free.
    key = require(["CARTESIA_API_KEY"])["CARTESIA_API_KEY"]
    r = httpx.get(
        "https://api.cartesia.ai/voices",
        params={"limit": 1},
        headers={"X-API-Key": key, "Cartesia-Version": "2025-04-16"},
        timeout=TIMEOUT,
    )
    return _http(r)


def check_database() -> str:
    from aura_agent import db

    with db.connect() as conn:
        conn.execute("SELECT 1")
    return "OK"


CHECKS: list[tuple[str, Callable[[], str]]] = [
    ("LiveKit", check_livekit),
    ("Deepgram", check_deepgram),
    ("Google Gemini", check_google),
    ("Sarvam", check_sarvam),
    ("Cartesia", check_cartesia),
    ("Neon Postgres", check_database),
]


def run_check(fn: Callable[[], str]) -> str:
    try:
        return fn()
    except ConfigError as exc:
        return f"FAIL ({exc.args[0].split('. ')[0]})"
    except httpx.HTTPError as exc:
        return f"FAIL ({type(exc).__name__})"
    except Exception as exc:  # SDK or driver errors may carry details; show the type only
        return f"FAIL ({type(exc).__name__})"


def main() -> int:
    failed = 0
    for name, fn in CHECKS:
        result = run_check(fn)
        failed += not result.startswith("OK")
        print(f"{name:<14} {result}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
