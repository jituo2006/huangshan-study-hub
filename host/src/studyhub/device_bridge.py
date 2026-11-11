"""One attached device, shared v1 envelopes and the existing business coordinator."""

import asyncio
import os
import re
import time
from uuid import uuid4

from .anki_runtime import build_runtime
from .ports import ByteTransport
from .protocol import FrameDecoder, ProtocolError, encode_frame
from .services.vocabulary import sync_vocabulary

LOCAL_REVEAL = "anki.local-reveal"


class DeviceBridge:
    def __init__(self, runtime, wire: ByteTransport, *, mode="uart", link=None, on_grade=None):
        self.runtime, self.wire = runtime, wire
        self.mode = mode
        self.link = link if link is not None else {}
        self.on_grade = on_grade
        self.decoder = FrameDecoder()
        self.connected = False
        self.local_reveal = False
        self.last_rx = 0.0
        self.last_hello = self.last_ping = self.last_snapshot = -100.0
        self.hello_id = self.ping_id = ""
        self.revision = 0
        self.pending = None
        self.last_view = None

    async def send(self, message):
        payload = message["payload"]
        view = payload.get("view")
        if self.local_reveal and view and view.get("state") == "question":
            enriched = {**view, "answer": self.runtime.review.answer, "ratings": self.runtime.review.ratings,
                        "cached_answer": True}
            try:
                frame = encode_frame({**message, "payload": {**payload, "view": enriched}})
            except ProtocolError:
                pass  # Keep the old reveal path if both faces cannot fit in one frame.
            else:
                await self.wire.write(frame)
                return
        await self.wire.write(encode_frame(message))

    def reset(self):
        self.connected = False
        if self.mode == "ble":
            self.wire.set_write_limit(20)
        self.local_reveal = False
        self.runtime.session = uuid4().hex
        self.decoder.reset()
        self.hello_id = self.ping_id = ""
        self.last_hello = self.last_ping = self.last_snapshot = -100.0
        self.revision = 0
        self.last_view = None
        self.link["phase"] = "waiting"
        # A dispatched grade is allowed to finish and journal its result.
        # It is never cancelled, automatically repeated or treated as a new operation.

    async def execute(self, request):
        started = time.monotonic()
        response = await self.runtime.handle(request, cached_answer=self.local_reveal)
        handled = time.monotonic()
        if request["op"] == "anki.grade" and response["status"] == "ok" and self.on_grade:
            self.on_grade()
        if self.connected and request["session"] == self.runtime.session:
            await self.send(response)
            # The response already delivered this view. Do not send its text again as a snapshot.
            self.last_view = response["payload"].get("view")
        print(f"device op={request['op']} request_id={request['request_id']} status={response['status']}"
              f" host_ms={(handled-started)*1000:.0f} tx_ms={(time.monotonic()-handled)*1000:.0f}", flush=True)

    async def receive(self, message, now):
        if message["session"] != self.runtime.session:
            return
        if message["type"] == "response":
            capabilities = message["payload"].get("capabilities")
            version = message["payload"].get("protocol")
            if (message["op"] == "system.hello" and message["request_id"] == self.hello_id
                    and message["status"] == "ok" and type(version) is int and version == 1
                    and isinstance(capabilities, list) and "anki" in capabilities):
                if not self.connected:
                    firmware = message["payload"].get("firmware", "")
                    firmware = firmware if isinstance(firmware, str) and re.fullmatch(r"[\w.-]{1,32}", firmware) else "-"
                    print(f"device connected protocol=1 transport={self.mode} firmware={firmware}", flush=True)
                self.connected = True
                self.local_reveal = LOCAL_REVEAL in capabilities
                if self.mode == "ble":
                    self.wire.set_write_limit(message["payload"].get("ble_rx_bytes", 20))
                self.link["phase"] = "connected"
                self.last_rx = now
            elif (self.connected and message["op"] == "system.ping"
                  and message["request_id"] == self.ping_id and message["status"] == "ok"):
                self.last_rx = now
            return
        if not self.connected or message["type"] != "request":
            return
        self.last_rx = now
        if self.pending and not self.pending.done():
            reply = {k: message[k] for k in ("v", "session", "request_id", "op")}
            reply.update(type="response", status="error", payload={}, error={"code": "BUSY", "message": "请等待上一操作确认"})
            if "operation_id" in message:
                reply["operation_id"] = message["operation_id"]
            await self.send(reply)
        else:
            if self.pending:
                self.pending.result()
            self.pending = asyncio.create_task(self.execute(message))

    async def tick(self, now):
        self.decoder.expire(now)
        if self.connected and now - self.last_rx > 6:
            print("device disconnected; no write replay", flush=True)
            self.reset()
        if not self.connected:
            if now - self.last_hello >= 2:
                hello = self.runtime.request("system.hello", {"protocol": 1, "capabilities": ["anki", LOCAL_REVEAL],
                                                              "firmware": "host-0.1"})
                self.hello_id = hello["request_id"]
                await self.wire.write(b"\n" + encode_frame(hello))
                self.last_hello = now
            return
        if now - self.last_ping >= 2:
            ping = self.runtime.request("system.ping")
            self.ping_id = ping["request_id"]
            await self.send(ping)
            self.last_ping = now
        if (not self.pending or self.pending.done()) and now - self.last_snapshot >= 2:
            if self.pending:
                self.pending.result()
            view = self.runtime.review.view()
            if view != self.last_view:
                self.revision += 1
                await self.send({"v": 1, "type": "event", "session": self.runtime.session,
                                 "op": "snapshot.updated", "payload": {"module": "anki", "revision": self.revision, "view": view}})
                self.last_view = view
            self.last_snapshot = now

    async def run(self):
        try:
            while True:
                data = await self.wire.read()
                now = time.monotonic()
                for message in self.decoder.feed(data, now=now):
                    await self.receive(message, now)
                await self.tick(now)
        finally:
            # Closing a link never retries a write; wait for a dispatched operation.
            self.connected = False
            self.link["phase"] = "disconnected"
            if self.pending:
                await asyncio.shield(self.pending)


async def uart_bridge(config, runtime, link, invalidate):
    from .transports.uart import UartTransport
    wire = UartTransport(config.serial_port, config.baudrate)
    print("串口已打开，请用板上 Start 开始；电脑 Anki 须保持运行。", flush=True)
    try:
        await DeviceBridge(runtime, wire, link=link, on_grade=invalidate).run()
    finally:
        wire.close()


async def ble_bridge(config, runtime, link, invalidate):
    try:
        from bleak.exc import BleakBluetoothNotAvailableError, BleakBluetoothNotAvailableReason, BleakError
    except ImportError:
        raise RuntimeError("请先安装 host/requirements-ble-macos.txt") from None
    from .transports.ble import connect, discover

    device_id = config.device_id
    print("正在寻找 StudyHub 蓝牙设备，板卡需已烧录支持 BLE 的固件并供电。", flush=True)
    while True:
        link["phase"] = "scanning"
        try:
            device = await discover(config.device_name, device_id)
            if device:
                device_id = device.address  # Reconnect to the same selected device.
                link["phase"] = "connecting"
                async with connect(device) as wire:
                    bridge = DeviceBridge(runtime, wire, mode="ble", link=link, on_grade=invalidate)
                    bridge.reset()
                    await bridge.run()
        except BleakBluetoothNotAvailableError as exc:
            if exc.reason not in {
                BleakBluetoothNotAvailableReason.POWERED_OFF,
                BleakBluetoothNotAvailableReason.UNKNOWN,
            }:
                raise RuntimeError("Mac 蓝牙不可用。请检查蓝牙适配器和应用的蓝牙权限。") from None
            print(f"Mac 蓝牙暂不可用（{exc.reason.name}），等待恢复后重新扫描。", flush=True)
        except (OSError, BleakError):
            print("BLE 链路中断，等待重连；不会重发评价。", flush=True)
        link["phase"] = "disconnected"
        await asyncio.sleep(2)


async def run_bridge(config, port):
    from .monitor import monitor_server
    endpoint = config.vocab_endpoint
    runtime = build_runtime(config, vocabulary_endpoint=endpoint)
    sync = None
    try:
        if endpoint:
            token = os.environ.get(config.vocab_token_env)
            if token and re.fullmatch(r"[0-9a-f]{64}", token):
                sync = asyncio.create_task(sync_vocabulary(runtime.journal, endpoint, token))
            else:
                print(f"词库同步只排队，请配置有效的 {config.vocab_token_env} 后重启桥接。", flush=True)
        async with monitor_server(config, port, mode=config.transport) as (link, invalidate):
            run = ble_bridge if config.transport == "ble" else uart_bridge
            await run(config, runtime, link, invalidate)
    finally:
        try:
            if sync:
                sync.cancel()
                await asyncio.gather(sync, return_exceptions=True)
        finally:
            runtime.journal.close()
