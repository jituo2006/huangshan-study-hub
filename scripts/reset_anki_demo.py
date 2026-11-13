#!/usr/bin/env python3
"""Explicit acceptance-test reset of the 100 project cards; never run on startup."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host/src"))
from seed_anki_demo import CARDS
from studyhub.config import load_config
from studyhub.services.anki import AnkiClient, AnkiError, card_text
from studyhub.services.vocabulary import vocabulary_record
from studyhub.storage.operations import OperationJournal


async def reset(config):
    client = AnkiClient(config.anki_endpoint, api_key=os.environ.get(config.anki_key_env) if config.anki_key_env else None)
    session = (await client.call("collection.get"))["session"]
    escaped = config.anki_deck.replace('\\', '\\\\').replace('"', '\\"')
    query = f'"deck:{escaped}" tag:studyhub_demo'
    notes, cursor = [], None
    while True:
        page = await client.call("notes.search", query=query, limit=100, session=session,
                                 **({"cursor": cursor} if cursor else {}))
        if page["ids"]:
            reply = await client.call("notes.getMany", ids=page["ids"], session=session)
            if any("error" in item for item in reply["items"]): raise RuntimeError("卡片读取失败，未执行清零")
            notes.extend(item["result"] for item in reply["items"])
        cursor = page.get("nextCursor")
        if not cursor: break
    words = {word for word, _ in CARDS}
    notes = [n for n in notes if n["fields"].get("Front", "").strip().lower() in words]
    found = [n["fields"]["Front"].strip().lower() for n in notes]
    ids = [card for note in notes for card in note["cardIds"]]
    if len(found) != 100 or set(found) != words or len(set(ids)) != 100 or len(ids) != 100:
        raise RuntimeError("需要恰好 100 个带 studyhub_demo 标签的示例词及 100 张卡；请先补齐词库。未执行清零。")
    timestamp = int(time.time() * 1000)
    records = []
    if config.vocab_endpoint:
        for note in notes:
            record = vocabulary_record(note["fields"]["Front"], card_text(note["fields"]["Back"]), 4, timestamp)
            if record is None: raise RuntimeError("词条不符合云端格式，未执行清零")
            records.append({**record, "endpoint": config.vocab_endpoint, "status": "unseen"})
    journal = OperationJournal(config.data_dir / "operations.sqlite3")
    op = "reset-" + uuid4().hex
    try:
        if journal.has_unresolved(): raise RuntimeError("存在未确认操作，请先在 Anki 核对，未执行清零")
        journal.prepare(op, "anki.reset", {"deck": config.anki_deck, "card_ids": ids})
        journal.transition(op, "DISPATCHED", {})
        try:
            reply = await client.call("scheduling.reset", write=True, cardIds=ids,
                                      restorePosition=True, resetCounts=True, log=True, session=session)
            if len(reply.get("items", [])) != 100 or any("error" in item for item in reply["items"]):
                raise RuntimeError("可能部分词卡已清零，请核对 Anki；不会自动重试")
            result = {"reset_cards": 100, "cloud_queued": len(records), "native_history_preserved": True}
            journal.transition(op, "CONFIRMED", result, vocabulary_batch=records)
        except Exception:
            # Native resets are per-item. A lost response may have changed some cards.
            if journal.get(op)["state"] == "DISPATCHED":
                journal.transition(op, "UNKNOWN", {"code": "RESULT_UNKNOWN", "message": "请核对 100 词重置结果"})
            raise
        print(json.dumps({"operation_id": op, **result}, ensure_ascii=False))
    finally: journal.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("host/config.example.toml"))
    parser.add_argument("--confirm-reset", required=True, choices=["RESET-100"])
    args = parser.parse_args()
    try: asyncio.run(reset(load_config(args.config)))
    except (AnkiError, RuntimeError) as exc: raise SystemExit(str(exc))
