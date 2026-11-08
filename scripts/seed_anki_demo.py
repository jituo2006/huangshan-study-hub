#!/usr/bin/env python3
"""Explicitly create a small, original text deck in the selected local Anki."""

import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host/src"))
from studyhub.services.anki import AnkiClient

CARDS = [
    ("algorithm", "算法：解决问题的一组明确步骤。"),
    ("concurrency", "并发：多个任务在同一时间段内交替或重叠推进。"),
    ("semaphore", "信号量：用于协调并发任务访问资源的同步机制。"),
    ("latency", "延迟：从发出请求到得到响应所经过的时间。"),
    ("throughput", "吞吐量：单位时间内完成的工作量。"),
    ("persistent", "持久的；在程序重启后仍然保留的。"),
    ("acknowledgement", "确认：接收方对收到或完成操作作出的明确回应。"),
    ("timeout", "超时：等待超过约定的时间上限。"),
    ("recover", "恢复：从故障或中断中回到可用状态。"),
    ("consistent", "一致的；多个视图或记录彼此吻合的。"),
]


async def seed():
    client = AnkiClient("http://127.0.0.1:8765")
    session = (await client.call("collection.get"))["session"]
    await client.call("decks.create", write=True, name="StudyHub-Test", session=session)
    existing = await client.call("notes.search", query='deck:"StudyHub-Test"', session=session)
    if existing.get("ids"):
        print("StudyHub-Test 已有卡片，保留原内容，不重复添加。")
        return
    note_types = await client.call("noteTypes.list", session=session)
    names = {item["name"] for item in note_types}
    if "Basic" not in names:
        raise SystemExit("当前资料库没有英文 Basic 模板；请使用项目专用测试资料库。")
    ids = []
    for front, back in CARDS:
        result = await client.call(
            "notes.create", write=True, noteType={"name": "Basic"}, deck={"name": "StudyHub-Test"},
            fields={"Front": front, "Back": back}, tags=["studyhub_demo"], session=session,
        )
        ids.append(result.get("noteId"))
    print(json.dumps({"deck": "StudyHub-Test", "created": len(ids), "original_demo_content": True}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(seed())
