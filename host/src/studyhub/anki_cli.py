"""Terminal front-end for the same Anki command coordinator as the preview."""

import asyncio
import json
import os

from .anki_runtime import build_runtime
from .services.anki import AnkiClient, AnkiError, ReviewSession


async def check(config) -> int:
    try:
        client = AnkiClient(config.anki_endpoint, api_key=os.environ.get(config.anki_key_env) if config.anki_key_env else None)
        info = await ReviewSession(client, config.anki_deck).check()
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if info["deck_exists"] else 2
    except AnkiError as exc:
        print(f"{exc.code}：{exc.message}")
        return 2


async def review(config) -> int:
    runtime = build_runtime(config)

    async def command(op, payload=None):
        from uuid import uuid4
        request = runtime.request(op, payload, operation_id=uuid4().hex if op == "anki.grade" else None)
        result = await runtime.handle(request)
        if "error" in result:
            print(result["error"]["message"])
        return result

    try:
        await command("anki.start")
        while True:
            view = runtime.review.view()
            print(f"\n[{view['deck']}] 本轮已确认 {view['confirmed_count']} 张")
            if view["state"] == "question":
                print(view["question"])
                action = input("回车揭示答案；q 结束：").strip()
                if action == "q":
                    await command("anki.end", {"review_session": view["review_session"]})
                    return 0
                if action:
                    continue
                await command("anki.reveal", {key: view[key] for key in ("review_session", "card_id", "card_revision")})
            elif view["state"] == "answer":
                print(view["answer"])
                print(" / ".join(f"{r['rating']} {r['label']} ({r['interval']})" for r in view["ratings"]))
                action = input("评价编号；q 结束：").strip()
                if action == "q":
                    await command("anki.end", {"review_session": view["review_session"]})
                    return 0
                if not action.isdigit():
                    continue
                await command("anki.grade", {**{key: view[key] for key in ("review_session", "card_id", "card_revision")}, "rating": int(action)})
            elif view["state"] == "unknown":
                print(view["message"])
                action = input("在 Anki 核对后输入 ack 结束本轮；其他输入退出并保留未知状态：").strip()
                if action == "ack":
                    await command("anki.end", {"review_session": view["review_session"], "acknowledge_unknown": True})
                return 2
            else:
                print(view.get("message") or "本轮结束")
                return 0 if view["state"] == "empty" else 2
    except (EOFError, KeyboardInterrupt):
        print("\n已退出；未确认评价不会自动重放。")
        return 0
    finally:
        runtime.journal.close()
