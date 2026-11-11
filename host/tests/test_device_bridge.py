import asyncio
from enum import Enum
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from studyhub.device_bridge import LOCAL_REVEAL, DeviceBridge, ble_bridge
from studyhub.protocol import FrameDecoder


class Wire:
    def __init__(self): self.frames = []
    async def write(self, data): self.frames.extend(FrameDecoder().feed(data))


class Review:
    state = "idle"
    def view(self): return {"state": self.state}


class Runtime:
    def __init__(self):
        self.session = "host-session"
        self.review = Review()
        self.calls = []
        self.wait = asyncio.Event()
    def request(self, op, payload=None):
        return {"v": 1, "type": "request", "session": self.session,
                "request_id": op.replace(".", "-"), "op": op, "payload": payload or {}}
    async def handle(self, request, *, cached_answer=False):
        self.calls.append(request)
        await self.wait.wait()
        return {**request, "type": "response", "status": "ok", "payload": {}}


class DeviceBridgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.runtime, self.wire = Runtime(), Wire()
        self.bridge = DeviceBridge(self.runtime, self.wire)

    async def connect(self, *capabilities):
        await self.bridge.tick(0)
        hello = self.wire.frames[-1]
        reply = {**hello, "type": "response", "status": "ok",
                 "payload": {"protocol": 1, "capabilities": ["anki", *capabilities]}}
        await self.bridge.receive(reply, 0.1)
        return reply

    async def test_prefetch_requires_board_capability_and_fits_one_frame(self):
        hello = await self.connect()
        self.runtime.review.state = "question"
        self.runtime.review.answer = "算法"
        self.runtime.review.ratings = [{"rating": 3, "interval": "1d"}]
        await self.bridge.tick(2.1)
        self.assertEqual(self.wire.frames[-1]["payload"]["view"], {"state": "question"})

        hello["payload"]["capabilities"].append(LOCAL_REVEAL)
        await self.bridge.receive(hello, 2.2)
        snapshot = self.wire.frames[-1]
        await self.bridge.send(snapshot)
        self.assertEqual(self.wire.frames[-1]["payload"]["view"], {
            "state": "question", "answer": "算法", "ratings": self.runtime.review.ratings,
            "cached_answer": True,
        })
        self.runtime.review.answer = "\x01" * 1024  # JSON escaping pushes the frame over 4096 bytes.
        await self.bridge.send(snapshot)
        self.assertEqual(self.wire.frames[-1], snapshot)

    async def test_hello_requires_matching_id_session_and_capability(self):
        good = await self.connect()
        self.assertTrue(self.bridge.connected)
        for change in ({"request_id": "wrong"}, {"session": "old"}, {"payload": {"protocol": 1, "capabilities": []}}):
            self.bridge.connected = False
            await self.bridge.receive({**good, **change}, 1)
            self.assertFalse(self.bridge.connected)

    async def test_ble_write_limit_is_negotiated_and_reset_on_reconnect(self):
        self.bridge.mode = "ble"
        self.wire.set_write_limit = Mock()
        reply = await self.connect()
        self.wire.set_write_limit.assert_called_with(20)
        reply["payload"]["ble_rx_bytes"] = 244
        await self.bridge.receive(reply, 0.2)
        self.wire.set_write_limit.assert_called_with(244)
        self.bridge.reset()
        self.wire.set_write_limit.assert_called_with(20)

    async def test_heartbeat_continues_while_business_waits(self):
        await self.connect()
        request = self.runtime.request("anki.start")
        await self.bridge.receive(request, 0.2)
        await asyncio.sleep(0)
        await self.bridge.tick(2.1)
        self.assertEqual(self.wire.frames[-1]["op"], "system.ping")
        self.assertEqual(len(self.runtime.calls), 1)
        self.runtime.wait.set()
        await self.bridge.pending

    async def test_busy_does_not_dispatch_second_write(self):
        await self.connect()
        request = {**self.runtime.request("anki.grade"), "operation_id": "grade-1"}
        await self.bridge.receive(request, 0.2)
        await asyncio.sleep(0)
        await self.bridge.receive({**request, "request_id": "second"}, 0.3)
        self.assertEqual(self.wire.frames[-1]["error"]["code"], "BUSY")
        self.assertEqual(len(self.runtime.calls), 1)
        self.runtime.wait.set()
        await self.bridge.pending

    async def test_disconnect_rotates_session_without_replaying_or_cancelling(self):
        await self.connect()
        old_session = self.runtime.session
        request = {**self.runtime.request("anki.grade"), "operation_id": "grade-1"}
        await self.bridge.receive(request, 0.2)
        await asyncio.sleep(0)
        await self.bridge.tick(7)
        self.assertFalse(self.bridge.connected)
        self.assertNotEqual(self.runtime.session, old_session)
        self.assertFalse(self.bridge.pending.cancelled())
        self.runtime.wait.set()
        await self.bridge.pending
        await self.bridge.receive(request, 7.1)
        self.assertEqual(len(self.runtime.calls), 1)
        self.assertFalse(any(x["op"] == "anki.grade" and x["type"] == "response" for x in self.wire.frames))

    async def test_snapshot_revision_increases_and_stale_ping_is_ignored(self):
        await self.connect()
        await self.bridge.tick(2.1)
        self.runtime.review.state = "question"
        await self.bridge.tick(4.2)
        snapshots = [x for x in self.wire.frames if x["type"] == "event"]
        self.assertEqual([x["payload"]["revision"] for x in snapshots], [1, 2])
        ping = {**self.runtime.request("system.ping"), "type": "response", "status": "ok", "request_id": "stale"}
        await self.bridge.receive(ping, 5)
        self.assertEqual(self.bridge.last_rx, 0.1)

    async def test_ble_scanning_retries_temporary_adapter_unavailability(self):
        class Reason(Enum):
            POWERED_OFF = 1
            UNKNOWN = 2
            DENIED_BY_USER = 3

        class BluetoothUnavailable(Exception):
            def __init__(self, reason):
                self.reason = reason

        exceptions = SimpleNamespace(
            BleakBluetoothNotAvailableError=BluetoothUnavailable,
            BleakBluetoothNotAvailableReason=Reason,
            BleakError=type("BleakError", (Exception,), {}),
        )
        scan = AsyncMock(side_effect=[
            BluetoothUnavailable(Reason.POWERED_OFF),
            BluetoothUnavailable(Reason.UNKNOWN),
            BluetoothUnavailable(Reason.DENIED_BY_USER),
        ])
        config = SimpleNamespace(device_id="", device_name="StudyHub")
        with (
            patch.dict(sys.modules, {"bleak": ModuleType("bleak"), "bleak.exc": exceptions}),
            patch("studyhub.transports.ble.discover", scan),
            patch("studyhub.device_bridge.asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            with self.assertRaisesRegex(RuntimeError, "蓝牙权限"):
                await ble_bridge(config, self.runtime, {}, None)
        self.assertEqual(scan.await_count, 3)
        self.assertEqual(sleep.await_count, 2)
