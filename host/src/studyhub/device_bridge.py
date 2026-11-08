"""One attached device, shared v1 envelopes and the existing business coordinator."""

import asyncio
import time
from uuid import uuid4

from .anki_runtime import build_runtime
from .protocol import FrameDecoder, encode_frame


class DeviceBridge:
    def __init__(self, runtime, wire):
        self.runtime, self.wire = runtime, wire
        self.decoder = FrameDecoder()
        self.connected = False
        self.last_rx = 0.0
        self.last_hello = self.last_ping = self.last_snapshot = -100.0
        self.hello_id = self.ping_id = ""
        self.revision = 0
        self.pending = None

    def send(self, message):
        self.wire.write(encode_frame(message))

    def reset(self):
        self.connected = False
        self.runtime.session = uuid4().hex
        self.decoder.reset()
        self.hello_id = self.ping_id = ""
        self.last_hello = -100.0
        self.revision = 0
        # A dispatched grade is allowed to finish and journal its result.
        # It is never cancelled, automatically repeated or treated as a new operation.

    async def execute(self, request):
        response = await self.runtime.handle(request)
        if self.connected and request["session"] == self.runtime.session:
            self.send(response)
        print(f"device op={request['op']} request_id={request['request_id']} status={response['status']}", flush=True)

    async def receive(self, message, now):
        if message["session"] != self.runtime.session:
            return
        if message["type"] == "response":
            if (message["op"] == "system.hello" and message["request_id"] == self.hello_id
                    and message["status"] == "ok" and message["payload"].get("protocol") == 1
                    and "anki" in message["payload"].get("capabilities", [])):
                if not self.connected:
                    print("device connected protocol=1 transport=uart", flush=True)
                self.connected = True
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
            self.send(reply)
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
                self.wire.write(b"\n")
                hello = self.runtime.request("system.hello", {"protocol": 1, "capabilities": ["anki"], "firmware": "host-0.1"})
                self.hello_id = hello["request_id"]
                self.send(hello)
                self.last_hello = now
            return
        if now - self.last_ping >= 2:
            ping = self.runtime.request("system.ping")
            self.ping_id = ping["request_id"]
            self.send(ping)
            self.last_ping = now
        if (not self.pending or self.pending.done()) and now - self.last_snapshot >= 2:
            if self.pending:
                self.pending.result()
            self.revision += 1
            self.send({"v": 1, "type": "event", "session": self.runtime.session,
                       "op": "snapshot.updated", "payload": {"module": "anki", "revision": self.revision, "view": self.runtime.review.view()}})
            self.last_snapshot = now

    async def run(self):
        try:
            while True:
                data = await asyncio.to_thread(self.wire.read)
                now = time.monotonic()
                for message in self.decoder.feed(data, now=now):
                    await self.receive(message, now)
                await self.tick(now)
        finally:
            # Closing a link never retries a write; wait for a dispatched operation.
            if self.pending:
                await asyncio.shield(self.pending)


async def uart_bridge(config):
    from .transports.uart import UartTransport
    if config.transport != "uart":
        raise RuntimeError("本次板卡调试需要 transport.mode=uart 的本地配置")
    runtime = build_runtime(config)
    wire = UartTransport(config.serial_port, config.baudrate)
    print("串口已打开，请用板上 Start 开始；电脑 Anki 须保持运行。", flush=True)
    try:
        await DeviceBridge(runtime, wire).run()
    finally:
        wire.close()
        runtime.journal.close()
