"""Interface boundaries only; these Protocols are not service implementations."""

from typing import Any, Literal, Protocol

Payload = dict[str, Any]
OperationState = Literal["PREPARED", "DISPATCHED", "CONFIRMED", "FAILED", "UNKNOWN"]


class ByteTransport(Protocol):
    """Connected byte stream; its owner opens/closes the physical link."""

    async def read(self) -> bytes: ...  # b"" is a short idle tick, not a frame boundary.
    async def write(self, data: bytes) -> None: ...  # Serialize whole outgoing frames.


class AnkiService(Protocol):
    async def start(self) -> Payload: ...
    async def reveal(self, review_session: str, card_id: str, revision: int) -> Payload: ...
    async def grade(
        self, review_session: str, card_id: str, revision: int, rating: int
    ) -> Payload: ...
    async def end(self, review_session: str) -> None: ...


class TodoService(Protocol):
    async def list_tasks(self, cursor: str | None = None) -> Payload: ...
    async def complete(self, task_id: str, revision: str) -> Payload: ...


class WeatherService(Protocol):
    async def get(self, refresh: bool = False) -> Payload: ...


class OperationStore(Protocol):
    # The coordinator owns this store; service clients cannot silently replay writes.
    def prepare(self, operation_id: str, op: str, payload: Payload) -> Payload: ...
    def transition(self, operation_id: str, state: OperationState, result: Payload) -> None: ...
    def get(self, operation_id: str) -> Payload | None: ...
