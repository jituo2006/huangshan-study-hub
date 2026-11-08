#!/usr/bin/env python3
"""Run three real reviews against the project's explicitly named demo deck.

Anki and the preview must already be running. This writes scheduling records for
StudyHub-Test, never retries an unconfirmed grade, and leaves the next card ready.
"""

import asyncio
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from urllib.request import build_opener, ProxyHandler, Request
from uuid import uuid4
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host/src"))
from studyhub.services.anki import AnkiClient

BASE = "http://127.0.0.1:8876"
OPENER = build_opener(ProxyHandler({}))


def local(path, payload=None):
    request = Request(
        BASE + path, data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Content-Type": "application/json"},
    )
    with OPENER.open(request, timeout=20) as response:
        return json.load(response)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "data/anki-integration/latest.json")
    args = parser.parse_args()
    client = AnkiClient("http://127.0.0.1:8765")
    snapshot = local("/api/state")
    if snapshot["view"]["deck"] != "StudyHub-Test":
        raise SystemExit("仅允许对 StudyHub-Test 专用示例牌组执行此测试")
    session = snapshot["session"]

    def command(op, payload=None, operation_id=None):
        message = {"v": 1, "type": "request", "session": session, "request_id": uuid4().hex, "op": op, "payload": payload or {}}
        if operation_id:
            message["operation_id"] = operation_id
        result = local("/api/command", message)
        if result["status"] != "ok":
            raise RuntimeError(result.get("error", {}).get("message", "integration command failed"))
        return result["payload"]

    info = command("system.status", {"refresh": True})["result"]["info"]
    collection = await client.call("collection.get")
    history_args = {"deck": {"name": "StudyHub-Test"}, "limit": 1000, "session": collection["session"]}
    before = await client.call("reviews.list", **history_args)
    before_ids = {item["id"] for item in before["items"]}
    if before.get("nextCursor"):
        raise SystemExit("示例牌组历史过多，请人工检查，不执行测试")
    command("anki.end", {"review_session": snapshot["view"]["review_session"]})
    view = command("anki.start")["view"]
    acknowledged = []
    for _ in range(3):
        assert view["state"] == "question" and "answer" not in view
        args = {key: view[key] for key in ("review_session", "card_id", "card_revision")}
        answer = command("anki.reveal", args)["view"]
        assert answer["state"] == "answer" and answer["answer"]
        assert any(item["rating"] == 4 for item in answer["ratings"])
        operation_id = uuid4().hex
        grade_args = {**args, "rating": 4}
        graded = command("anki.grade", grade_args, operation_id)
        assert graded["result"]["confirmed"] is True
        record = command("operation.get", operation_id=operation_id)["result"]
        assert record["state"] == "CONFIRMED"
        replay = command("anki.grade", grade_args, operation_id)
        assert replay["result"]["replayed"] is True
        assert replay["view"]["confirmed_count"] == graded["view"]["confirmed_count"]
        acknowledged.append(graded["result"]["review_id"])
        view = graded["view"]
    after = await client.call("reviews.list", **history_args)
    after_ids = {item["id"] for item in after["items"]}
    new_ids = after_ids - before_ids
    assert len(new_ids) == 3 and new_ids == set(acknowledged)
    assert view["confirmed_count"] == 3
    evidence = {
        "record_date": datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(),
        "scope": "real local Anki / original StudyHub-Test deck; no board",
        "anki_version": info["anki_version"], "anki_connect_api_major": info["api_major"],
        "scheduler": collection["scheduler"], "before_review_count": len(before_ids),
        "after_review_count": len(after_ids), "confirmed_reviews": 3,
        "duplicate_requests": 3, "additional_reviews_from_duplicates": 0,
        "new_review_ids": sorted(new_ids), "final_view_state": view["state"],
        "next_question_available": view["state"] == "question",
    }
    path = args.output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
