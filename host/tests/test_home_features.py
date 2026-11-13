import asyncio
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from studyhub.anki_runtime import AnkiRuntime
from studyhub.services.anki import AnkiError
from studyhub.services.weather import Weather
from studyhub.storage.operations import OperationJournal


class HomeFeatureTests(unittest.IsolatedAsyncioTestCase):
    async def test_extra_is_confirmed_once_and_lost_reply_is_not_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = OperationJournal(Path(temp) / "ops.sqlite3")
            key = Path(temp) / "native.key"; key.write_text("a" * 64)
            review = SimpleNamespace(state="empty", deck="StudyHub-Test", problem="", start=AsyncMock(),
                                     view=lambda: {"state": "empty"}, freeze=lambda *a, **k: None)
            runtime = AnkiRuntime(review, journal, native_key_path=key)
            request = runtime.request("anki.extra", operation_id="extra-1")
            try:
                with patch("studyhub.services.anki_extra.extend_today", new=AsyncMock(return_value={"added_today": 10})) as extra:
                    first = await runtime.handle(request)
                    again = await runtime.handle(request)
                    self.assertEqual(first["status"], "ok")
                    self.assertTrue(again["payload"]["result"]["replayed"])
                    self.assertEqual(extra.await_count, 1)
                request = runtime.request("anki.extra", operation_id="extra-lost")
                with patch("studyhub.services.anki_extra.extend_today", new=AsyncMock(side_effect=AnkiError("RESULT_UNKNOWN", "lost", uncertain=True))) as extra:
                    self.assertEqual((await runtime.handle(request))["status"], "unknown")
                    self.assertEqual((await runtime.handle(request))["status"], "unknown")
                    self.assertEqual(extra.await_count, 1)
            finally: journal.close()

    async def test_weather_returns_dated_cache_after_network_failure(self):
        weather = Weather(SimpleNamespace())
        snapshot = dict(text="Beijing\nOpen-Meteo\nFetched: original", source="Open-Meteo",
                        observed_at="2026-11-13T20:00", fetched_at="original", cached=False)
        with patch.object(weather, "_read", return_value=snapshot):
            self.assertFalse((await weather.get())["cached"])
        with patch.object(weather, "_read", side_effect=OSError()):
            cached = await weather.get(refresh=True)
        self.assertTrue(cached["cached"])
        self.assertEqual(cached["fetched_at"], "original")
        self.assertIn("Offline / cached", cached["text"])

    async def test_weather_does_not_wait_for_anki_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = OperationJournal(Path(temp) / "ops.sqlite3")
            review = SimpleNamespace(view=lambda: {}, freeze=lambda *a, **k: None)
            weather = SimpleNamespace(get=AsyncMock(return_value={"text": "weather"}))
            runtime = AnkiRuntime(review, journal, weather=weather)
            try:
                async with runtime.lock:
                    reply = await asyncio.wait_for(runtime.handle(runtime.request("weather.get")), .2)
                self.assertEqual(reply["status"], "ok")
            finally: journal.close()

    async def test_reset_batch_and_unseen_migration_preserve_existing_records(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = OperationJournal(Path(temp) / "ops.sqlite3")
            try:
                journal.prepare("reset-test", "anki.reset", {})
                journal.transition("reset-test", "DISPATCHED", {})
                records = [dict(endpoint="https://example.com/v1/vocabulary", word="word" + str(i), translation_zh="测试",
                                status="unseen", reviewed_at_ms=1794570000000) for i in range(100)]
                journal.transition("reset-test", "CONFIRMED", {}, vocabulary_batch=records)
                count = journal._connection.execute("SELECT count(*) FROM vocabulary_pending WHERE status='unseen'").fetchone()[0]
                self.assertEqual(count, 100)
            finally: journal.close()
        db = sqlite3.connect(":memory:")
        migrations = Path(__file__).resolve().parents[2] / "cloud/vocabulary/migrations"
        db.executescript((migrations / "0001_vocabulary.sql").read_text())
        db.execute("INSERT INTO vocabulary VALUES ('existing','原有','familiar',1794570000000,'old')")
        db.executescript((migrations / "0002_unseen.sql").read_text())
        self.assertEqual(db.execute("SELECT status FROM vocabulary").fetchone()[0], "familiar")
        db.execute("UPDATE vocabulary SET status='unseen'")
        db.close()
