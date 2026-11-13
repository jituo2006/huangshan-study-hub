"""Local Anki command coordinator, reusable by a future BLE/UART transport."""

import asyncio
import sqlite3
from uuid import uuid4

from .protocol import encode_frame, validate_envelope
from .services.anki import AnkiError, ReviewSession
from .services.vocabulary import vocabulary_record
from .storage.operations import OperationConflict, OperationJournal


class AnkiRuntime:
    def __init__(self, review: ReviewSession, journal: OperationJournal, *, vocabulary_endpoint: str = "", weather=None, native_key_path=None, todo=None):
        self.review, self.journal = review, journal
        self.vocabulary_endpoint = vocabulary_endpoint
        self.weather, self.native_key_path = weather, native_key_path
        self.todo = todo
        self.session = uuid4().hex
        self.info: dict = {}
        self.lock = asyncio.Lock()
        if journal.has_unresolved():
            review.freeze("存在上次未确认的评价，请先到 Anki 核对，再确认结束本轮", unknown=True)

    def snapshot(self) -> dict:
        return {"session": self.session, "info": self.info, "view": self.review.view()}

    def request(self, op: str, payload: dict | None = None, *, operation_id: str | None = None) -> dict:
        result = {
            "v": 1, "type": "request", "session": self.session,
            "request_id": uuid4().hex, "op": op, "payload": payload or {},
        }
        if operation_id:
            result["operation_id"] = operation_id
        return result

    @staticmethod
    def _card_args(payload: dict, *, rating: bool = False):
        expected = {"review_session", "card_id", "card_revision"} | ({"rating"} if rating else set())
        if set(payload) != expected:
            raise AnkiError("INVALID_PARAMS", "卡片请求字段不完整或包含未知字段")
        if (
            not isinstance(payload["review_session"], str) or not payload["review_session"]
            or not isinstance(payload["card_id"], str) or not payload["card_id"]
            or type(payload["card_revision"]) is not int or payload["card_revision"] < 1
            or (rating and type(payload["rating"]) is not int)
        ):
            raise AnkiError("INVALID_PARAMS", "卡片请求字段类型无效")
        args = [payload["review_session"], payload["card_id"], payload["card_revision"]]
        return args + [payload["rating"]] if rating else args

    async def _grade(self, operation_id: str, payload: dict, *, cached_answer: bool = False) -> dict:
        card = dict(payload)
        reveal = card.pop("reveal_before_grade", False)
        if "reveal_before_grade" in payload and (reveal is not True or not cached_answer):
            raise AnkiError("INVALID_PARAMS", "当前连接不支持本地翻卡评价")
        args = self._card_args(card, rating=True)
        record = self.journal.prepare(operation_id, "anki.grade", payload)
        if record["state"] == "CONFIRMED":
            return {**record["result"], "replayed": True}
        if record["state"] == "FAILED":
            error = record["result"]
            raise AnkiError(error.get("code", "REJECTED"), error.get("message", "本次操作未执行"))
        if record["state"] != "PREPARED":
            self.review.freeze("该评价结果待核实，请先到 Anki 核对", unknown=True)
            raise AnkiError("RESULT_UNKNOWN", "该评价结果待核实，不会重新提交")
        if self.journal.has_unresolved():
            self.journal.transition(operation_id, "FAILED", {"code": "RESULT_UNKNOWN", "message": "存在未核实评价"})
            self.review.freeze("存在未核实评价，请先核对 Anki", unknown=True)
            raise AnkiError("RESULT_UNKNOWN", "存在未核实评价，请先核对 Anki")
        if reveal and self.review.state == "question":
            try:
                await self.review.reveal(*args[:-1])
            except AnkiError as exc:
                self.journal.transition(operation_id, "FAILED", {"code": exc.code, "message": exc.message})
                raise
        self.journal.transition(operation_id, "DISPATCHED", {})
        try:
            result = await self.review.grade(
                *args, on_handle=lambda handle: self.journal.set_handle(operation_id, handle),
            )
        except AnkiError as exc:
            self.journal.transition(
                operation_id, "UNKNOWN" if exc.uncertain else "FAILED",
                {"code": exc.code, "message": exc.message},
            )
            raise
        except Exception:
            self.journal.transition(operation_id, "UNKNOWN", {"code": "RESULT_UNKNOWN", "message": "请核对电脑端评价结果"})
            self.review.freeze("评价结果待核实，请到 Anki 核对", unknown=True)
            raise AnkiError("RESULT_UNKNOWN", "评价结果待核实，不会重新提交", uncertain=True) from None
        try:
            vocabulary = None
            if self.vocabulary_endpoint:
                vocabulary = vocabulary_record(self.review.question, self.review.answer, args[-1], result["review_id"])
                if vocabulary is None:
                    print(f"跳过词库同步 operation_id={operation_id} reason=卡面格式或复习时间不符合要求", flush=True)
                else:
                    vocabulary["endpoint"] = self.vocabulary_endpoint
            self.journal.transition(operation_id, "CONFIRMED", result, vocabulary=vocabulary)
        except sqlite3.Error:
            self.review.freeze("Anki 已响应，但本地记录保存失败，请核对后结束本轮", unknown=True)
            raise AnkiError("RESULT_UNKNOWN", "本地确认记录未保存，不会自动重试", uncertain=True) from None
        await self.review.advance()
        return result

    async def _extra(self, request):
        from .services.anki_extra import native_key, extend_today
        if request["payload"]:
            raise AnkiError("INVALID_PARAMS", "+10 takes no extra parameters")
        op_id = request["operation_id"]
        record = self.journal.prepare(op_id, "anki.extra", {})
        if record["state"] == "CONFIRMED": return {**record["result"], "replayed": True}
        if record["state"] == "FAILED":
            raise AnkiError(record["result"]["code"], record["result"]["message"])
        if record["state"] != "PREPARED":
            raise AnkiError("RESULT_UNKNOWN", "Check today's Anki limit before continuing.")
        try:
            if self.review.state not in {"idle", "empty"} or self.journal.has_unresolved():
                raise AnkiError("BUSY", "End the review and check pending operations first.")
            if self.native_key_path is None:
                raise AnkiError("CONFIG_REQUIRED", "Anki +10 companion is not configured.")
            key = native_key(self.native_key_path)
        except AnkiError as exc:
            self.journal.transition(op_id, "FAILED", {"code": exc.code, "message": exc.message})
            raise
        self.journal.transition(op_id, "DISPATCHED", {})
        try:
            result = await extend_today(self.review.deck, op_id, key)
        except AnkiError as exc:
            self.journal.transition(op_id, "UNKNOWN" if exc.uncertain else "FAILED", {"code": exc.code, "message": exc.message})
            if exc.uncertain: self.review.freeze(exc.message, unknown=True)
            raise
        self.journal.transition(op_id, "CONFIRMED", result)
        try:
            await self.review.start()
            self.review.problem = "+10 new cards available today (up to remaining stock)."
        except AnkiError as exc:
            self.review.freeze("Today +10 confirmed. " + exc.message)
        return result

    async def _dispatch(self, request: dict, *, cached_answer: bool = False) -> dict:
        op, payload = request["op"], request["payload"]
        if op.startswith("todo."):
            if self.todo is None: raise AnkiError("CONFIG_REQUIRED", "Tasks are not configured")
            try:
                return await asyncio.to_thread(self.todo.execute, op, payload, request.get("operation_id"))
            except sqlite3.Error:
                raise AnkiError("SERVICE_UNAVAILABLE", "Task storage unavailable. Reload before editing.") from None
        if op == "weather.get":
            if set(payload) - {"refresh"} or ("refresh" in payload and type(payload["refresh"]) is not bool):
                raise AnkiError("INVALID_PARAMS", "Invalid weather refresh")
            if self.weather is None: raise AnkiError("CONFIG_REQUIRED", "Weather is not configured")
            return await self.weather.get(payload.get("refresh", False))
        if op == "anki.extra": return await self._extra(request)
        if op in {"system.hello", "system.status"}:
            if payload.get("refresh"):
                self.info = await self.review.check()
            return {"info": self.info}
        if op == "anki.start":
            if payload:
                raise AnkiError("INVALID_PARAMS", "开始操作不接受额外参数")
            if self.journal.has_unresolved():
                raise AnkiError("RESULT_UNKNOWN", "请先核对上次未确认的评价")
            await self.review.start()
            return {"started": True}
        if op == "anki.reveal":
            await self.review.reveal(*self._card_args(payload))
            return {"revealed": True}
        if op == "anki.grade":
            return await self._grade(request["operation_id"], payload, cached_answer=cached_answer)
        if op == "anki.end":
            if set(payload) - {"review_session", "acknowledge_unknown"}:
                raise AnkiError("INVALID_PARAMS", "结束请求包含未知参数")
            if self.journal.has_unresolved() and payload.get("acknowledge_unknown") is not True:
                raise AnkiError("RESULT_UNKNOWN", "请先在 Anki 核对，再确认结束本轮")
            await self.review.end(payload.get("review_session", ""))
            if payload.get("acknowledge_unknown") is True:
                self.journal.acknowledge_unknown()
            return {"ended": True}
        if op == "operation.get":
            record = self.journal.get(request["operation_id"])
            if not record:
                raise AnkiError("NOT_FOUND", "没有找到该操作记录")
            return record
        raise AnkiError("UNSUPPORTED_OPERATION", "本地初版目前只接入 Anki")

    async def handle(self, request: dict, *, cached_answer: bool = False) -> dict:
        validate_envelope(request)
        encode_frame(request)
        if request["type"] != "request":
            raise AnkiError("INVALID_PARAMS", "协调器只接受请求")
        response = {key: request[key] for key in ("v", "session", "request_id", "op")}
        response["type"] = "response"
        if "operation_id" in request:
            response["operation_id"] = request["operation_id"]
        try:
            if request["session"] != self.session:
                raise AnkiError("STALE_OBJECT", "电脑程序会话已变化，请刷新本地页面")
            if request["op"] == "system.ping":
                result = {"alive": True}
            elif request["op"] == "weather.get" or request["op"].startswith("todo."):
                result = await self._dispatch(request)
            else:
                async with self.lock:
                    result = await self._dispatch(request, cached_answer=cached_answer)
            separate = request["op"] == "weather.get" or request["op"].startswith("todo.")
            response.update(status="ok", payload={"result": result, **({} if separate else {"view": self.review.view()})})
        except (AnkiError, OperationConflict) as exc:
            uncertain = isinstance(exc, AnkiError) and (exc.uncertain or exc.code == "RESULT_UNKNOWN")
            response.update(
                status="unknown" if uncertain else "error",
                payload={} if request["op"] == "weather.get" or request["op"].startswith("todo.") else {"view": self.review.view()},
                error={"code": exc.code if isinstance(exc, AnkiError) else "OPERATION_CONFLICT",
                       "message": str(exc) if isinstance(exc, AnkiError) else "同一操作编号对应不同参数"},
            )
        encode_frame(response)
        return response


def build_runtime(config, *, vocabulary_endpoint: str = ""):
    import os
    from .services.anki import AnkiClient
    from .services.weather import Weather
    from .services.todo import Todo

    client = AnkiClient(config.anki_endpoint, api_key=os.environ.get(config.anki_key_env) if config.anki_key_env else None)
    return AnkiRuntime(
        ReviewSession(client, config.anki_deck), OperationJournal(config.data_dir / "operations.sqlite3"),
        vocabulary_endpoint=vocabulary_endpoint,
        weather=Weather(config), native_key_path=config.data_dir / "studyhub-native.key",
        todo=Todo(config.data_dir / "tasks.sqlite3", config.timezone),
    )
