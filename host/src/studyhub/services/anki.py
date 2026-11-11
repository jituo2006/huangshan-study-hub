"""AnkiConnect API v1 client and a single text-card review session.

No GUI, transport, scheduler implementation or direct collection database access.
"""

import asyncio
from dataclasses import dataclass
from html.parser import HTMLParser
import itertools
import json
import re
import time
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urlunparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

RATINGS = {1: ("again", "重来"), 2: ("hard", "困难"), 3: ("good", "良好"), 4: ("easy", "简单")}
_PRE_EXECUTION_ERRORS = {
    "notFound", "invalidParams", "validationFailed", "conflict", "staleSession",
    "invalidState", "busy", "vetoed", "editorConflict", "collectionUnavailable",
    "unsupportedCapability", "authenticationRequired", "methodNotFound",
}
_ERROR_MAP = {
    "conflict": ("STALE_OBJECT", "Anki 卡片状态已变化，请结束本轮后重新开始"),
    "staleSession": ("STALE_OBJECT", "Anki 资料库已变化，请重新开始"),
    "invalidState": ("STALE_OBJECT", "Anki 当前不处于预期复习状态"),
    "busy": ("BUSY", "Anki 正在处理其他操作，请稍后再试"),
    "notFound": ("NOT_FOUND", "Anki 中没有找到指定对象"),
    "collectionUnavailable": ("SERVICE_UNAVAILABLE", "请打开 Anki 的资料库"),
    "editorConflict": ("BUSY", "请先关闭 Anki 中相关卡片的编辑窗口"),
    "vetoed": ("REJECTED", "Anki 扩展拒绝了本次评价，本次未计为完成"),
}


class AnkiError(Exception):
    def __init__(self, code: str, message: str, *, uncertain: bool = False, handle: str | None = None):
        super().__init__(message)
        self.code, self.message, self.uncertain, self.handle = code, message, uncertain, handle


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AnkiClient:
    """Bounded local HTTP calls. Writes are never retried automatically."""

    def __init__(self, endpoint: str, *, api_key: str | None = None, timeout: float = 4.0):
        try:
            url = urlparse(endpoint)
            port = url.port
        except ValueError:
            raise AnkiError("CONFIG_REQUIRED", "Anki 地址无效") from None
        if (
            url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username or url.password or url.query or url.fragment or port == 0
            or url.path.rstrip("/") not in {"", "/api/v1"}
        ):
            raise AnkiError("CONFIG_REQUIRED", "请使用本机 AnkiConnect 地址")
        self.endpoint = urlunparse(url._replace(path="/api/v1"))
        self.api_key, self.timeout = api_key, timeout
        self._ids = itertools.count(1)
        self._opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _http(self, method: str, params: dict, write: bool, timeout: float) -> Any:
        request_id = next(self._ids)
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        body = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}).encode()
        request = Request(self.endpoint, data=body, headers=headers, method="POST")
        try:
            with self._opener.open(request, timeout=timeout) as response:
                data = response.read(4 * 1024 * 1024 + 1)
            if len(data) > 4 * 1024 * 1024:
                raise ValueError("response limit")
            reply = json.loads(data)
            if not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0" or reply.get("id") != request_id:
                raise ValueError("response envelope")
            if "error" in reply:
                error = reply["error"]
                kind = error.get("data", {}).get("type", "internalError") if isinstance(error, dict) else "internalError"
                code, message = _ERROR_MAP.get(kind, ("SERVICE_ERROR", "Anki 未能完成请求，请检查电脑端状态"))
                raise AnkiError(code, message, uncertain=write and kind not in _PRE_EXECUTION_ERRORS)
            if "result" not in reply:
                raise ValueError("missing result")
            return reply["result"]
        except HTTPError as exc:
            if exc.code in {401, 403}:
                raise AnkiError("AUTH_REQUIRED", "请检查 AnkiConnect 的本地授权配置") from None
            if exc.code == 404:
                raise AnkiError("INCOMPATIBLE_API", "需要支持 /api/v1 的 AnkiConnect；请检查扩展版本") from None
            raise AnkiError("SERVICE_UNAVAILABLE", "Anki HTTP 请求失败", uncertain=write) from None
        except AnkiError:
            raise
        except (OSError, URLError, ValueError, TypeError, AttributeError, RecursionError):
            raise AnkiError(
                "RESULT_UNKNOWN" if write else "SERVICE_UNAVAILABLE",
                "评价结果待核实，请在 Anki 核对，勿重复提交" if write else "无法连接 AnkiConnect，请启动 Anki 并启用扩展",
                uncertain=write,
            ) from None

    async def call(self, method: str, *, write: bool = False, timeout: float | None = None, **params):
        started = time.monotonic()
        try:
            return await asyncio.to_thread(self._http, method, params, write, timeout or self.timeout)
        finally:
            if method.startswith("reviewer.") or method == "operations.get":
                print(f"anki rpc={method} elapsed_ms={(time.monotonic()-started)*1000:.0f}", flush=True)

    async def operation(
        self, method: str, *, write: bool = False, deadline_seconds: float = 10,
        on_handle: Callable[[str], None] | None = None, **params,
    ):
        deadline = time.monotonic() + deadline_seconds
        handle = await self.call(method, write=write, **params)
        if not isinstance(handle, dict) or not isinstance(handle.get("operationId"), str):
            raise AnkiError("SERVICE_ERROR", "Anki 未返回有效操作编号", uncertain=write)
        operation_id = handle["operationId"]
        if on_handle:
            on_handle(operation_id)
        while time.monotonic() < deadline:
            try:
                result = await self.call(
                    "operations.get", operationId=operation_id,
                    timeout=min(self.timeout, max(0.05, deadline - time.monotonic())),
                )
                if not isinstance(result, dict):
                    raise AnkiError("SERVICE_ERROR", "Anki 操作状态无效")
                if result.get("state") == "succeeded":
                    return result["result"]
                if result.get("state") in {"failed", "cancelled"}:
                    kind = (result.get("error") or {}).get("data", {}).get("type", "internalError")
                    code, message = _ERROR_MAP.get(kind, ("SERVICE_ERROR", "Anki 操作失败，请核对电脑端"))
                    raise AnkiError(code, message, uncertain=write and kind not in _PRE_EXECUTION_ERRORS)
                if result.get("state") not in {"queued", "running", "waitingForUser"}:
                    raise AnkiError("SERVICE_ERROR", "Anki 操作状态无法识别")
            except AnkiError as exc:
                if write and (exc.uncertain or exc.code in {"SERVICE_UNAVAILABLE", "SERVICE_ERROR", "NOT_FOUND"}):
                    raise AnkiError("RESULT_UNKNOWN", "评价已发出，结果待核实", uncertain=True, handle=operation_id) from None
                raise
            await asyncio.sleep(0.05)
        raise AnkiError("RESULT_UNKNOWN" if write else "TIMEOUT", "Anki 操作等待超时", uncertain=write, handle=operation_id)


class _TextCard(HTMLParser):
    def __init__(self, answer_only: bool):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.in_style = 0
        self.answer_only = answer_only

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in {"img", "audio", "video", "svg", "canvas", "math", "iframe", "object", "script"}:
            raise AnkiError("UNSUPPORTED_CONTENT", "初版仅支持文本词卡，请改用文本牌组")
        if "cloze" in attributes.get("class", "").split():
            raise AnkiError("UNSUPPORTED_CONTENT", "初版暂不支持挖空模板")
        if tag == "style":
            self.in_style += 1
        if self.answer_only and tag == "hr" and attributes.get("id") == "answer":
            self.parts.clear()
        if tag in {"br", "hr", "div", "p", "li"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = max(0, self.in_style - 1)
        if tag in {"div", "p", "li"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.in_style:
            self.parts.append(data)


def card_text(html: str, *, answer_only: bool = False) -> str:
    if not isinstance(html, str) or len(html.encode("utf-8")) > 64 * 1024:
        raise AnkiError("UNSUPPORTED_CONTENT", "词卡内容过大或格式无效")
    if re.search(r"\[sound:|\[latex\]|\\\(|\\\[", html, re.IGNORECASE):
        raise AnkiError("UNSUPPORTED_CONTENT", "初版暂不支持音频或公式词卡")
    parser = _TextCard(answer_only)
    parser.feed(html)
    parser.close()
    text = "\n".join(line.strip() for line in "".join(parser.parts).splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text or len(text.encode("utf-8")) > 1024:
        raise AnkiError("UNSUPPORTED_CONTENT", "词卡文本为空或超过 1024 字节，请调整测试牌组")
    return text


@dataclass
class ReviewSession:
    client: AnkiClient
    deck: str
    review_session: str = ""
    collection_session: str = ""
    card_id: str = ""
    revision: int = 0
    token: str = ""
    state: str = "idle"
    question: str = ""
    answer: str = ""
    ratings: list | None = None
    confirmed_count: int = 0
    problem: str = ""

    def view(self) -> dict:
        result = {
            "state": self.state, "deck": self.deck, "review_session": self.review_session,
            "card_id": self.card_id, "card_revision": self.revision,
            "confirmed_count": self.confirmed_count, "message": self.problem,
        }
        if self.state in {"question", "answer"}:
            result["question"] = self.question
        if self.state == "answer":
            result.update(answer=self.answer, ratings=self.ratings)
        return result

    def freeze(self, message: str, *, unknown: bool = False):
        self.state = "unknown" if unknown else "error"
        self.problem = message
        self.token = ""

    async def check(self) -> dict:
        description = await self.client.call("api.describe")
        needed = {"reviewer.get", "reviewer.showAnswer", "reviewer.answer", "application.navigate", "operations.get"}
        if not isinstance(description, dict) or description.get("apiMajor") != 1:
            raise AnkiError("INCOMPATIBLE_API", "AnkiConnect 不支持所需 API v1")
        available = {item["name"] for item in description.get("methods", []) if item.get("available")}
        if not needed <= available:
            raise AnkiError("INCOMPATIBLE_API", "AnkiConnect 缺少所需复习能力")
        collection = await self.client.call("collection.get")
        decks = await self.client.call("decks.list", session=collection["session"])
        return {
            "anki_version": description.get("ankiVersion"), "api_major": 1,
            "profile": collection.get("profile"), "configured_deck": self.deck,
            "deck_exists": any(item.get("name") == self.deck for item in decks),
        }

    def _install_card(self, raw: dict):
        if not raw.get("active"):
            self.state, self.card_id, self.token = "empty", "", ""
            self.problem = "当前没有可复习的卡片，可稍后再试"
            self.question, self.answer, self.ratings = "", "", []
            return
        card, rendered = raw["card"], raw["rendered"]
        question = card_text(rendered["questionHtml"])
        answer = card_text(rendered["answerHtml"], answer_only=True)
        if not isinstance(raw.get("stateToken"), str) or not raw["stateToken"]:
            raise AnkiError("INCOMPATIBLE_API", "Anki 没有返回有效卡片状态令牌")
        offered = []
        for item in raw.get("answers", []):
            for rating, (name, label) in RATINGS.items():
                if item.get("rating") == name:
                    offered.append({"rating": rating, "label": label, "interval": item.get("label", "")})
        if not offered or raw.get("side") not in {"question", "answer"}:
            raise AnkiError("INCOMPATIBLE_API", "Anki 复习状态或评价选项无效")
        self.card_id, self.token = str(card["id"]), raw["stateToken"]
        self.question, self.answer, self.ratings = question, answer, offered
        self.revision += 1
        self.state, self.problem = raw["side"], ""

    async def start(self) -> dict:
        if self.state in {"question", "answer", "unknown"}:
            raise AnkiError("BUSY", "请先结束当前复习会话")
        self.collection_session = (await self.client.call("collection.get"))["session"]
        decks = await self.client.call("decks.list", session=self.collection_session)
        if not any(item.get("name") == self.deck for item in decks):
            raise AnkiError("NOT_FOUND", "指定牌组不存在，请先准备测试牌组或修改配置")
        await self.client.operation(
            "application.navigate", view="review", deck={"name": self.deck}, session=self.collection_session,
        )
        self.review_session, self.confirmed_count = uuid4().hex, 0
        try:
            self._install_card(await self.client.call("reviewer.get", session=self.collection_session))
        except AnkiError as exc:
            self.freeze(exc.message)
            raise
        return self.view()

    async def _guard(self, review_session: str, card_id: str, revision: int, *, side: str):
        if self.state == "unknown":
            raise AnkiError("RESULT_UNKNOWN", "请核对 Anki 后结束当前会话")
        if (review_session, card_id, revision) != (self.review_session, self.card_id, self.revision):
            raise AnkiError("STALE_OBJECT", "请求对应旧卡片或旧会话")
        if self.state != side:
            raise AnkiError("INVALID_STATE", "请按问题、揭示答案、评价的顺序操作")
        raw = await self.client.call("reviewer.get", session=self.collection_session)
        if (
            not raw.get("active") or str(raw["card"]["id"]) != self.card_id
            or raw.get("side") != side
        ):
            self.freeze("Anki 当前卡片或显示状态已变化，请重新开始")
            raise AnkiError("STALE_OBJECT", self.problem)
        # Tokens are opaque handles: a read may mint a new handle for the same
        # underlying state. Retain the original token and let Anki validate it
        # atomically at showAnswer/answer, rather than comparing token strings.

    async def reveal(self, review_session: str, card_id: str, revision: int) -> dict:
        expected_side = "answer" if self.state == "answer" else "question"
        await self._guard(review_session, card_id, revision, side=expected_side)
        if self.state == "question":
            try:
                await self.client.call("reviewer.showAnswer", stateToken=self.token, session=self.collection_session)
            except AnkiError as exc:
                self.freeze(exc.message)
                raise
            self.state = "answer"
        return self.view()

    async def grade(
        self, review_session: str, card_id: str, revision: int, rating: int,
        *, on_handle: Callable[[str], None] | None = None,
    ) -> dict:
        await self._guard(review_session, card_id, revision, side="answer")
        if type(rating) is not int or rating not in {item["rating"] for item in self.ratings or []}:
            raise AnkiError("INVALID_RATING", "只能选择当前卡片提供的评价")
        try:
            result = await self.client.operation(
                "reviewer.answer", write=True, stateToken=self.token,
                rating=RATINGS[rating][0], session=self.collection_session, on_handle=on_handle,
            )
            if not isinstance(result, dict) or str(result.get("cardId")) != self.card_id:
                raise AnkiError("RESULT_UNKNOWN", "Anki 返回的评价对象不一致", uncertain=True)
        except AnkiError as exc:
            if exc.uncertain:
                self.freeze("评价结果待核实，请检查 Anki 后结束本轮", unknown=True)
            elif exc.code == "STALE_OBJECT":
                self.freeze(exc.message)
            raise
        self.confirmed_count += 1
        self.state, self.token = "submitted", ""
        return {"confirmed": True, "card_id": self.card_id, "review_id": result.get("reviewId"), "confirmed_count": self.confirmed_count}

    async def advance(self):
        try:
            self._install_card(await self.client.call("reviewer.get", session=self.collection_session))
        except AnkiError as exc:
            self.freeze("上一张评价已确认；下一张读取失败，请结束本轮后重试")
            return exc
        return None

    async def end(self, review_session: str) -> None:
        if self.review_session and review_session != self.review_session:
            raise AnkiError("STALE_OBJECT", "无法结束其他复习会话")
        self.state, self.problem, self.token = "idle", "", ""
        self.question, self.answer, self.ratings = "", "", []
        self.card_id, self.review_session = "", ""
