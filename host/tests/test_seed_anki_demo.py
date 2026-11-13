"""Check extending an existing deck preserves its notes and shared preset."""

import importlib.util
import io
from pathlib import Path
from contextlib import redirect_stdout
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "seed_anki_demo", Path(__file__).resolve().parents[2] / "scripts/seed_anki_demo.py")
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


class SeedTests(unittest.IsolatedAsyncioTestCase):
    async def test_extend_ten_to_hundred_and_rerun_without_duplicates(self):
        notes = {str(i): {"Front": w, "Back": meaning} for i, (w, meaning) in enumerate(seed.CARDS[:10])}
        original = {key: dict(value) for key, value in notes.items()}
        presets = [{"id": "1", "name": "Default"}]
        calls = []

        class Client:
            def __init__(self, *args, **kwargs): pass
            async def call(self, method, **kwargs):
                calls.append((method, kwargs))
                if method == "collection.get": return {"session": "test"}
                if method == "decks.create": return {}
                if method == "notes.search": return {"ids": list(notes), "nextCursor": None}
                if method == "notes.getMany": return {"items": [{"result": {"fields": notes[n]}} for n in kwargs["ids"]]}
                if method == "noteTypes.list": return [{"name": "Basic"}]
                if method == "notes.create":
                    key = str(len(notes)); notes[key] = kwargs["fields"]; return {"noteId": key}
                if method == "deckPresets.list": return list(presets)
                if method == "decks.get": return {"presetId": "1"}
                if method == "deckPresets.create":
                    presets.append({"id": "2", "name": kwargs["name"]}); return presets[-1]
                if method == "decks.getCounts": return {"total": len(notes)}
                raise AssertionError(method)
            async def operation(self, method, **kwargs):
                calls.append((method, kwargs))
                if method == "deckPresets.update":
                    return {"id": "2", "settings": kwargs["settings"]}
                if method == "deckPresets.assign":
                    return {"items": [{"result": {"changed": True}}]}
                raise AssertionError(method)

        with patch.object(seed, "AnkiClient", Client), redirect_stdout(io.StringIO()):
            await seed.seed()
            self.assertEqual(len(notes), 100)
            await seed.seed()
        self.assertEqual(len(notes), 100)
        self.assertEqual({k: notes[k] for k in original}, original)
        self.assertEqual(len([m for m, _ in calls if m == "notes.create"]), 90)
        self.assertEqual(len([m for m, _ in calls if m == "deckPresets.create"]), 1)
        self.assertTrue(all(p["settings"] == {"newPerDay": 10} for m, p in calls if m == "deckPresets.update"))
        self.assertTrue(all(p["preset"] == {"id": "2"} for m, p in calls if m == "deckPresets.assign"))
