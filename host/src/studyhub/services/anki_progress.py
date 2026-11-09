"""Read-only Anki scheduling data for the Mac progress view."""

import asyncio
from datetime import datetime, timezone
import time

from .anki import AnkiError, card_text

ROW_LIMIT = 24
REFRESH_SECONDS = 5


def _results(reply):
    return [row["result"] for row in reply["items"] if "result" in row]


def _word(note):
    fields = note.get("fields", {})
    value = fields.get("Front") or next(iter(fields.values()), "")
    try:
        return card_text(value)
    except AnkiError:
        return "（此卡片没有可显示的纯文本正面）"


class AnkiProgress:
    def __init__(self, client, deck):
        self.client, self.deck = client, deck
        self.lock = asyncio.Lock()
        self.last = None
        self.error = ""
        self.refresh_at = 0.0
        self.generation = 0

    def invalidate(self):
        # A confirmed board grade makes the next page refresh read Anki again.
        self.generation += 1
        self.refresh_at = 0.0

    async def _read(self):
        collection = await self.client.call("collection.get")
        session = collection["session"]
        deck = {"name": self.deck}
        escaped = self.deck.replace("\\", "\\\\").replace('"', '\\"')
        query = f'"deck:{escaped}"'
        counts, search, latest = await asyncio.gather(
            self.client.call("decks.getCounts", deck=deck, includeChildren=True, session=session),
            self.client.call("cards.search", query=query, limit=ROW_LIMIT, session=session),
            # The native latest-ID method only accepts deck/cardIds/membership.
            self.client.call("reviews.getLatestId", deck=deck, session=session),
        )
        recent = None
        if latest.get("id"):
            result = await self.client.call("reviews.list", deck=deck, afterId=str(int(latest["id"]) - 1), limit=1, session=session)
            if result["items"]:
                recent = result["items"][0]
        ids = list(search["ids"][:ROW_LIMIT])
        if recent and recent["cardId"] not in ids:
            ids = [recent["cardId"], *ids[:ROW_LIMIT-1]]
        cards = _results(await self.client.call("cards.getMany", ids=ids, session=session)) if ids else []
        note_ids = list(dict.fromkeys(card["noteId"] for card in cards))
        notes = _results(await self.client.call("notes.getMany", ids=note_ids, session=session)) if note_ids else []
        words = {note["id"]: _word(note) for note in notes}
        rows = []
        for card in cards:
            state = card["scheduling"]
            rows.append({"card_id": card["id"], "word": words.get(card["noteId"], "（词卡不可读取）"),
                         **{key: state.get(key) for key in ("queue", "due", "intervalDays", "learningIntervalSeconds",
                                                           "repetitions", "lapses", "fsrsMemory")}})
        if recent:
            recent = {key: recent[key] for key in ("id", "cardId", "answeredAt", "rating", "interval")}
            recent["word"] = next((r["word"] for r in rows if r["card_id"] == recent["cardId"]), "（词卡不可读取）")
        return {"source": "AnkiConnect API v1", "fetched_at": datetime.now(timezone.utc).isoformat(),
                "scheduler": collection["scheduler"], "counts": {key: counts[key] for key in ("new", "learning", "review", "total")},
                "rows": rows, "truncated": bool(search.get("nextCursor")), "latest_review": recent}

    async def snapshot(self):
        async with self.lock:
            if time.monotonic() >= self.refresh_at:
                generation = self.generation
                try:
                    self.last = await self._read()
                    self.error = ""
                except AnkiError as exc:
                    self.error = exc.message
                except (KeyError, TypeError, ValueError):
                    self.error = "Anki 返回了无法读取的调度信息"
                if generation == self.generation:
                    self.refresh_at = time.monotonic() + REFRESH_SECONDS
        return {"deck": self.deck, "data": self.last, "error": self.error, "cached": bool(self.error and self.last)}
