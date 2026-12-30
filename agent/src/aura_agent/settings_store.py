"""Reading the control-panel settings from Neon, and keeping them current during a call.

Two rules keep replies fast:
  - A reply never waits on the database. The settings live in memory (LiveSettings.current) and a
    background task refreshes them every few seconds.
  - The refresh uses its own database connection, so it can never hold the lock the order tools use.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .settings import DEFAULTS, Settings, settings_from_row

logger = logging.getLogger("aria.settings")

POLL_INTERVAL_S = 2.0
FETCH_TIMEOUT_S = 3.0
FIRST_LOAD_WAIT_S = 0.3  # how long the greeting waits for the first load, at most

# One statement, so a refresh costs one network round trip (about 0.3 s to Neon from India, not four of them).
# The LEFT JOIN still returns a row if the settings row is missing, so the voices are always read.
SQL_SNAPSHOT = """
SELECT s.speed, s.tone, s.voice, s.language, s.reply_length, s.custom_instructions,
       (SELECT coalesce(json_agg(json_build_object(
                   'key', v.key, 'cartesia_voice_id', v.cartesia_voice_id, 'sarvam_speaker', v.sarvam_speaker)
               ORDER BY v.sort_order), '[]'::json) FROM voices v) AS voices
FROM (SELECT 1) AS one LEFT JOIN settings s ON s.id = 1
"""


@dataclass(frozen=True)
class VoiceChoice:
    """One voice, named on both TTS providers."""

    key: str
    cartesia_voice_id: str
    sarvam_speaker: str


@dataclass(frozen=True)
class SettingsSnapshot:
    settings: Settings
    voices: Mapping[str, VoiceChoice]


def snapshot_from_row(row: Mapping[str, Any]) -> SettingsSnapshot:
    """Turn the row SQL_SNAPSHOT returns into settings and voices. Pure, so it is tested without a database."""
    voices = {v["key"]: VoiceChoice(v["key"], v["cartesia_voice_id"], v["sarvam_speaker"]) for v in row.get("voices") or []}
    if row.get("tone") is None:  # no settings row at all
        return SettingsSnapshot(DEFAULTS, voices)
    return SettingsSnapshot(settings_from_row(row, voices=set(voices)), voices)


class SettingsStore:
    async def fetch(self) -> SettingsSnapshot:  # pragma: no cover - interface
        raise NotImplementedError


class PostgresSettingsStore(SettingsStore):
    """Keeps one connection of its own and reopens it if Neon has closed it."""

    def __init__(self, database_url: str, *, connect_timeout: int = 3) -> None:
        self._url = database_url
        self._connect_timeout = connect_timeout
        self._conn: psycopg.Connection | None = None
        self._lock = threading.Lock()

    async def fetch(self) -> SettingsSnapshot:
        return await asyncio.to_thread(self._fetch_blocking)

    def warm(self) -> None:
        """Open the connection now (the worker does this while it prewarms), so the first read of a call is fast."""
        with self._lock:
            self._connection()

    def _fetch_blocking(self) -> SettingsSnapshot:
        with self._lock:
            for attempt in (1, 2):
                try:
                    row = self._connection().execute(SQL_SNAPSHOT).fetchone()
                    break
                except (psycopg.OperationalError, psycopg.InterfaceError):
                    self.close()  # Neon may have dropped an idle connection: reconnect once
                    if attempt == 2:
                        raise
        return snapshot_from_row(row)

    def _connection(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(
                self._url, row_factory=dict_row, connect_timeout=self._connect_timeout, autocommit=True
            )
        return self._conn

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None


class InMemorySettingsStore(SettingsStore):
    """For tests and offline runs. Change .snapshot to simulate a manager saving new settings."""

    def __init__(self, settings: Settings = DEFAULTS, voices: Mapping[str, VoiceChoice] | None = None) -> None:
        self.snapshot = SettingsSnapshot(settings, voices or {})
        self.fail = False
        self.delay = 0.0
        self.fetches = 0

    async def fetch(self) -> SettingsSnapshot:
        self.fetches += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise ConnectionError("simulated outage")
        return self.snapshot


ChangeHandler = Callable[[Settings, Settings, Mapping[str, VoiceChoice]], Awaitable[None]]


class LiveSettings:
    """The settings of one call, kept current in memory.

    `current` is what the call uses right now. A background task fetches the table every `interval`
    seconds; when something changed it calls `on_change(new, old, voices)` once. A failed or slow fetch is
    logged and ignored, and the call carries on with the last good settings.
    """

    def __init__(
        self,
        store: SettingsStore,
        on_change: ChangeHandler,
        *,
        interval: float = POLL_INTERVAL_S,
        timeout: float = FETCH_TIMEOUT_S,
    ) -> None:
        self._store = store
        self._on_change = on_change
        self._interval = interval
        self._timeout = timeout
        self.current: Settings = DEFAULTS
        self.voices: Mapping[str, VoiceChoice] = {}
        self._first_load = asyncio.Event()
        self._applied_once = False
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="live-settings")

    async def wait_for_first_load(self, timeout: float = FIRST_LOAD_WAIT_S) -> None:
        """Give the first fetch a moment to finish. Never raises and never waits longer than `timeout`."""
        try:
            await asyncio.wait_for(self._first_load.wait(), timeout)
        except asyncio.TimeoutError:
            pass

    async def refresh(self) -> bool:
        """One fetch. Returns True if the settings changed and were applied."""
        try:
            snapshot = await asyncio.wait_for(self._store.fetch(), self._timeout)
        except Exception as exc:  # database down, slow, or the table is missing: keep what we have
            logger.warning("settings refresh failed, keeping the current settings: %s", type(exc).__name__)
            self._first_load.set()  # never leave the greeting waiting on a failing database
            return False
        old, old_voices = self.current, self.voices
        self.current, self.voices = snapshot.settings, snapshot.voices
        # The first successful fetch is always applied, even if it equals the defaults.
        changed = not self._applied_once or snapshot.settings != old or snapshot.voices != old_voices
        self._applied_once = True
        try:
            if changed:
                await self._on_change(snapshot.settings, old, snapshot.voices)
        except Exception as exc:
            logger.warning("could not apply new settings: %s", type(exc).__name__)
        finally:
            self._first_load.set()  # after applying, so the greeting uses the saved voice
        return changed

    async def _run(self) -> None:
        while True:
            await self.refresh()
            await asyncio.sleep(self._interval)

    async def aclose(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        close = getattr(self._store, "close", None)
        if close:
            await asyncio.to_thread(close)
