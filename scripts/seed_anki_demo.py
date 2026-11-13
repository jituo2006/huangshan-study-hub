#!/usr/bin/env python3
"""Extend the original demo to 100 words, preserving existing Anki progress."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host/src"))
from studyhub.services.anki import AnkiClient
from studyhub.config import load_config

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
    ("analyze", "分析：把问题拆分成部分，研究其关系。"),
    ("approach", "方法；处理问题或接近目标的方式。"),
    ("assess", "评估：判断事物的质量、价值或影响。"),
    ("assume", "假设；在尚未证明时暂时认为某事成立。"),
    ("benefit", "益处；使人或事物得到帮助。"),
    ("challenge", "挑战；需要努力解决的困难。"),
    ("clarify", "澄清：让含义或情况变得清楚。"),
    ("combine", "结合：把多个部分放在一起。"),
    ("compare", "比较：考察事物之间的相同和不同。"),
    ("complex", "复杂的；包含多个相互关联的部分。"),
    ("concept", "概念：对某类事物形成的抽象认识。"),
    ("conclude", "得出结论；结束一段讨论或过程。"),
    ("conduct", "进行；组织并实施研究或活动。"),
    ("confirm", "确认：核实信息或结果确实成立。"),
    ("consider", "考虑：仔细思考可能的选择。"),
    ("constant", "恒定的；在一定范围内保持不变的。"),
    ("construct", "构建：把各部分组织成完整的事物。"),
    ("consume", "消耗；使用时间、能量或资源。"),
    ("context", "背景；帮助理解信息的前后情况。"),
    ("contribute", "贡献；为共同目标提供帮助或资源。"),
    ("convert", "转换：把一种形式变成另一种形式。"),
    ("crucial", "关键的；对结果有决定性影响的。"),
    ("define", "定义：明确说明概念的含义或范围。"),
    ("demonstrate", "展示；用实例或证据说明某事。"),
    ("derive", "推导；从已有信息中获得结论。"),
    ("detect", "检测；发现某个对象、信号或变化。"),
    ("determine", "确定；查明事实或作出决定。"),
    ("develop", "发展；逐步形成或改进。"),
    ("distinct", "不同的；可以清楚区分的。"),
    ("efficient", "高效的；以较少资源完成任务的。"),
    ("eliminate", "消除；移去不需要的事物。"),
    ("emerge", "出现；逐渐显露出来。"),
    ("enable", "使能够；提供完成某事的条件。"),
    ("enhance", "增强；提高质量、能力或效果。"),
    ("ensure", "确保：采取措施使某事能够实现。"),
    ("estimate", "估计：依据现有信息作出近似判断。"),
    ("evaluate", "评价；按一定标准判断效果或价值。"),
    ("evidence", "证据：支持某种判断的事实或信息。"),
    ("expand", "扩展；增加规模、范围或内容。"),
    ("explicit", "明确的；直接表达而没有隐含的。"),
    ("factor", "因素；影响结果的条件之一。"),
    ("feasible", "可行的；在现实条件下能够实施的。"),
    ("flexible", "灵活的；能够适应不同情况的。"),
    ("fundamental", "基本的；构成其他事物基础的。"),
    ("generate", "生成；产生新的内容、能量或结果。"),
    ("hypothesis", "假说：需要通过证据检验的解释。"),
    ("identify", "识别；确定事物的身份或性质。"),
    ("illustrate", "说明；用例子或图示解释。"),
    ("implement", "实现；把计划或设计付诸实践。"),
    ("imply", "意味着；间接表达某种含义。"),
    ("indicate", "表明；提供某种情况存在的迹象。"),
    ("infer", "推断；从已有事实得出判断。"),
    ("initial", "最初的；发生在开始阶段的。"),
    ("integrate", "整合；使多个部分协同成为整体。"),
    ("interpret", "解释；说明信息、现象或结果的含义。"),
    ("investigate", "调查；系统地研究问题或原因。"),
    ("maintain", "维持；使某种状态继续存在。"),
    ("method", "方法；完成任务所采用的步骤或方式。"),
    ("modify", "修改；对已有内容作局部改变。"),
    ("monitor", "监测；持续观察状态或变化。"),
    ("objective", "目标；也指基于事实而非个人感受的。"),
    ("obtain", "获得；通过行动取得所需事物。"),
    ("occur", "发生；出现于某个时间或地点。"),
    ("optimize", "优化；在约束下改善性能或效果。"),
    ("parameter", "参数；描述系统或模型特征的量。"),
    ("perceive", "感知；通过感官或理解意识到某事。"),
    ("potential", "潜在的；也指尚未充分发挥的能力。"),
    ("precise", "精确的；表达或测量细致准确的。"),
    ("predict", "预测；依据已有信息判断未来情况。"),
    ("principle", "原理；指导行为或解释现象的基本规则。"),
    ("priority", "优先事项；先于其他事项处理的顺序。"),
    ("procedure", "程序；按顺序执行的一系列步骤。"),
    ("process", "过程；也指对信息或材料进行处理。"),
    ("relevant", "相关的；与当前问题有直接联系的。"),
    ("reliable", "可靠的；能够稳定提供可信结果的。"),
    ("require", "需要；把某事作为必要条件。"),
    ("resolve", "解决；找到处理问题或冲突的方法。"),
    ("resource", "资源；可用于完成目标的材料或能力。"),
    ("respond", "回应；对请求或变化作出反应。"),
    ("restrict", "限制；把范围或数量控制在一定程度。"),
    ("retain", "保留；继续持有或记住某事。"),
    ("robust", "稳健的；在干扰或变化下仍能正常工作的。"),
    ("sequence", "顺序；按一定次序排列的一系列事物。"),
    ("significant", "显著的；具有重要意义或明显影响的。"),
    ("simulate", "模拟；用模型重现系统或过程的行为。"),
    ("specific", "具体的；明确指向某个对象或范围的。"),
    ("sufficient", "足够的；能够满足某种需求的。"),
    ("transfer", "转移；把事物从一处移到另一处。"),
    ("validate", "验证；检查是否满足预期条件或要求。"),
    ("variable", "变量；数值或状态可以改变的量。"),
]


async def seed(config=None):
    if len(CARDS) != 100 or len({front for front, _ in CARDS}) != 100:
        raise ValueError("词库必须包含 100 个不同单词")
    deck = config.anki_deck if config else "StudyHub-Test"
    client = AnkiClient(config.anki_endpoint if config else "http://127.0.0.1:8765",
                        api_key=os.environ.get(config.anki_key_env) if config and config.anki_key_env else None)
    session = (await client.call("collection.get"))["session"]
    await client.call("decks.create", write=True, name=deck, session=session)
    escaped = deck.replace('\\', '\\\\').replace('"', '\\"')
    query = f'"deck:{escaped}"'
    fronts = set()
    cursor = None
    while True:
        page = await client.call("notes.search", query=query, limit=100, session=session,
                                 **({"cursor": cursor} if cursor else {}))
        if page["ids"]:
            notes = await client.call("notes.getMany", ids=page["ids"], session=session)
            for item in notes["items"]:
                if "error" in item:
                    raise RuntimeError("无法读取已有卡片，停止导入以避免重复")
                fronts.add(item["result"]["fields"].get("Front", "").strip().casefold())
        cursor = page.get("nextCursor")
        if not cursor:
            break
    note_types = await client.call("noteTypes.list", session=session)
    names = {item["name"] for item in note_types}
    if "Basic" not in names:
        raise SystemExit("当前资料库没有英文 Basic 模板；请使用项目专用测试资料库。")
    ids = []
    for front, back in CARDS:
        if front.casefold() in fronts:
            continue
        result = await client.call(
            "notes.create", write=True, noteType={"name": "Basic"}, deck={"name": deck},
            fields={"Front": front, "Back": back}, tags=["studyhub_demo"], session=session,
        )
        ids.append(result.get("noteId"))
    # Dedicated preset: do not change settings shared with unrelated decks.
    preset_name = "StudyHub 10 new words per day"
    presets = await client.call("deckPresets.list", session=session)
    if not any(p["name"] == preset_name for p in presets):
        current = await client.call("decks.get", deck={"name": deck}, session=session)
        await client.call("deckPresets.create", write=True, name=preset_name,
                          cloneFrom={"id": current["presetId"]}, session=session)
    preset = await client.operation("deckPresets.update", write=True, preset={"name": preset_name},
                               settings={"newPerDay": 10}, session=session)
    assigned = await client.operation("deckPresets.assign", write=True, decks=[{"name": deck}],
                                 preset={"id": preset["id"]}, session=session)
    if any("error" in item for item in assigned["items"]):
        raise RuntimeError("词卡已保留，但每日上限配置失败，请在 Anki 检查牌组选项")
    counts = await client.call("decks.getCounts", deck={"name": deck}, session=session)
    print(json.dumps({"deck": deck, "created": len(ids), "catalog_words": len(CARDS),
                      "new_per_day": preset["settings"]["newPerDay"], "counts": counts,
                      "existing_progress_preserved": True}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="使用桥接相同配置；默认 StudyHub-Test / 127.0.0.1:8765")
    args = parser.parse_args()
    asyncio.run(seed(load_config(args.config) if args.config else None))
