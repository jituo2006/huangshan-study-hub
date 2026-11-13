"""Bounded v1 JSON envelopes over a byte stream, independent of BLE/UART."""

from collections import deque
import json
import math
import re
import time
from typing import Any

PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 4096  # Includes the terminating LF.
MAX_PAYLOAD_DEPTH = 16
PARTIAL_FRAME_TIMEOUT_SECONDS = 3.0
BLE_SERVICE_UUID = "7882c000-6f5f-4dcb-a47c-f198f5a854ac"
BLE_RX_UUID = "7882c001-6f5f-4dcb-a47c-f198f5a854ac"
BLE_TX_UUID = "7882c002-6f5f-4dcb-a47c-f198f5a854ac"

REQUEST_OPERATIONS = frozenset({
    "system.hello", "system.ping", "system.status",
    "anki.start", "anki.reveal", "anki.grade", "anki.end", "anki.extra",
    "todo.list", "todo.create", "todo.complete", "weather.get", "operation.get",
})
EVENT_OPERATIONS = frozenset({"snapshot.updated", "system.log"})
OPERATION_ID_REQUIRED = frozenset({"anki.grade", "anki.extra", "todo.create", "todo.complete", "operation.get"})
_IDENTIFIER = re.compile(r"[A-Za-z0-9._:-]{1,96}\Z")
_ERROR_CODE = re.compile(r"[A-Z0-9_]{1,64}\Z")
_FIELDS = frozenset({
    "v", "type", "session", "op", "payload", "request_id",
    "operation_id", "status", "error",
})


class ProtocolError(ValueError):
    """Invalid envelope or frame; messages intentionally omit raw payloads."""


def _identifier(value: Any) -> bool:
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _json_value(value: Any, depth: int = 0) -> None:
    if depth > MAX_PAYLOAD_DEPTH:
        raise ProtocolError("Payload nesting exceeds limit")
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float) and math.isfinite(value):
        return
    if isinstance(value, list):
        for item in value:
            _json_value(item, depth + 1)
        return
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        for item in value.values():
            _json_value(item, depth + 1)
        return
    raise ProtocolError("Payload must contain finite JSON values and string keys")


def validate_envelope(message: Any) -> dict[str, Any]:
    if not isinstance(message, dict):
        raise ProtocolError("Envelope must be an object")
    if set(message) - _FIELDS:
        raise ProtocolError("Unknown envelope field")
    if type(message.get("v")) is not int or message["v"] != PROTOCOL_VERSION:
        raise ProtocolError("Unsupported protocol version")
    kind = message.get("type")
    if kind not in ("request", "response", "event"):
        raise ProtocolError("Invalid envelope type")
    if not _identifier(message.get("session")):
        raise ProtocolError("Invalid session identifier")
    if not isinstance(message.get("payload"), dict):
        raise ProtocolError("Payload must be an object")
    _json_value(message["payload"])

    op = message.get("op")
    if kind == "event":
        if not isinstance(op, str) or op not in EVENT_OPERATIONS:
            raise ProtocolError("Unknown event operation")
        if any(key in message for key in ("request_id", "operation_id", "status", "error")):
            raise ProtocolError("Event cannot contain request or response fields")
        return message

    if not isinstance(op, str) or op not in REQUEST_OPERATIONS:
        raise ProtocolError("Unknown request operation")
    if not _identifier(message.get("request_id")):
        raise ProtocolError("Invalid request identifier")
    if op in OPERATION_ID_REQUIRED and not _identifier(message.get("operation_id")):
        raise ProtocolError("Operation identifier is required")
    if "operation_id" in message and not _identifier(message["operation_id"]):
        raise ProtocolError("Invalid operation identifier")

    if kind == "request":
        if "status" in message or "error" in message:
            raise ProtocolError("Request cannot contain response fields")
        return message

    status = message.get("status")
    if status not in ("ok", "error", "unknown"):
        raise ProtocolError("Invalid response status")
    if status == "error" and "error" not in message:
        raise ProtocolError("Error response requires an error object")
    if status == "ok" and "error" in message:
        raise ProtocolError("Successful response cannot contain an error")
    if "error" in message:
        error = message["error"]
        if not isinstance(error, dict) or set(error) != {"code", "message"}:
            raise ProtocolError("Invalid error object")
        if not isinstance(error["code"], str) or not _ERROR_CODE.fullmatch(error["code"]):
            raise ProtocolError("Invalid error code")
        if not isinstance(error["message"], str) or not 1 <= len(error["message"]) <= 256:
            raise ProtocolError("Invalid error message")
    return message


def encode_frame(message: dict[str, Any]) -> bytes:
    validate_envelope(message)
    try:
        frame = json.dumps(
            message, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8") + b"\n"
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ProtocolError("Envelope cannot be encoded as UTF-8 JSON") from None
    if len(frame) > MAX_FRAME_BYTES:
        raise ProtocolError("Frame exceeds byte limit")
    return frame


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    raise ProtocolError("Non-finite JSON constant")


class FrameDecoder:
    """Reassemble bounded LF-delimited frames and recover at a delimiter.

    A link loop must call expire() periodically even when no data arrives.
    Diagnostics are bounded and do not retain malformed content.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._started_at: float | None = None
        self._discarding = False
        self.rejected_frames = 0
        self.errors: deque[str] = deque(maxlen=16)

    @property
    def buffered_bytes(self) -> int:
        return len(self._buffer)

    def reset(self) -> None:
        """Reset stream state on disconnect; diagnostic counts are retained."""
        self._buffer.clear()
        self._started_at = None
        self._discarding = False

    def _reject(self, code: str) -> None:
        self.rejected_frames += 1
        self.errors.append(code)

    def expire(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if self._started_at is None or now - self._started_at < PARTIAL_FRAME_TIMEOUT_SECONDS:
            return False
        self._buffer.clear()
        self._started_at = None
        self._discarding = True
        self._reject("PARTIAL_TIMEOUT")
        return True

    def feed(self, chunk: bytes, *, now: float | None = None) -> list[dict[str, Any]]:
        if not isinstance(chunk, bytes):
            raise TypeError("Byte transport must yield bytes")
        now = time.monotonic() if now is None else now
        self.expire(now)
        messages = []
        for byte in chunk:
            if self._discarding:
                if byte == 10:
                    self._discarding = False
                continue
            if byte == 10:
                data = bytes(self._buffer)
                self._buffer.clear()
                self._started_at = None
                if not data:
                    continue
                try:
                    value = json.loads(
                        data.decode("utf-8"), object_pairs_hook=_unique_object,
                        parse_constant=_reject_constant,
                    )
                    message = validate_envelope(value)
                    # Escaped unpaired surrogates and excessive encoded size are invalid too.
                    encode_frame(message)
                    messages.append(message)
                except (ValueError, UnicodeError, RecursionError):
                    self._reject("INVALID_FRAME")
                continue
            if len(self._buffer) >= MAX_FRAME_BYTES - 1:
                self._buffer.clear()
                self._started_at = None
                self._discarding = True
                self._reject("FRAME_TOO_LARGE")
                continue
            if self._started_at is None:
                self._started_at = now
            self._buffer.append(byte)
        return messages
