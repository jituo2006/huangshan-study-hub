"""Bleak Central: bounded byte transport with no Anki knowledge."""

import asyncio
from contextlib import asynccontextmanager

from ..protocol import BLE_RX_UUID, BLE_SERVICE_UUID, BLE_TX_UUID

CHUNK_BYTES = 20
RX_QUEUE_SLOTS = 256


class BleTransport:
    def __init__(self, client):
        self.client = client
        self.incoming = asyncio.Queue(maxsize=RX_QUEUE_SLOTS)
        self.write_lock = asyncio.Lock()
        self.lost = False
        self.write_bytes = CHUNK_BYTES

    def set_write_limit(self, board_bytes):
        if type(board_bytes) is not int or not CHUNK_BYTES <= board_bytes <= 244:
            board_bytes = CHUNK_BYTES
        self.write_bytes = min(board_bytes, max(CHUNK_BYTES, self.client.mtu_size - 3))
        print(f"BLE write_bytes={self.write_bytes} mtu={self.client.mtu_size}", flush=True)

    def notification(self, _, data):
        # Bleak invokes this on the owning loop. Copy only; parse in the bridge.
        if self.lost or not data:
            return
        if len(data) > CHUNK_BYTES or self.incoming.full():
            self.lost = True  # Reconnect rather than accepting a corrupted byte stream.
        else:
            self.incoming.put_nowait(bytes(data))

    async def read(self):
        if self.lost or not self.client.is_connected:
            raise OSError("BLE 链路已断开或接收缓冲溢出")
        try:
            return await asyncio.wait_for(self.incoming.get(), 0.05)
        except TimeoutError:
            return b""

    async def write(self, data):
        async with self.write_lock:
            chunk_bytes = self.write_bytes
            try:
                async with asyncio.timeout(3):
                    for offset in range(0, len(data), chunk_bytes):
                        if self.lost or not self.client.is_connected:
                            raise OSError("BLE 链路已断开")
                        await self.client.write_gatt_char(BLE_RX_UUID, data[offset:offset+chunk_bytes], response=True)
            except TimeoutError:
                self.lost = True
                raise OSError("BLE 帧发送超时；不重发业务请求") from None


async def discover(name, device_id=""):
    from bleak import BleakScanner

    seen = await BleakScanner.discover(timeout=5, service_uuids=[BLE_SERVICE_UUID], return_adv=True)
    matches = []
    for device, adv in seen.values():
        if BLE_SERVICE_UUID not in {uuid.lower() for uuid in adv.service_uuids}:
            continue
        if (adv.local_name or device.name) != name:
            continue
        if not device_id or device.address.casefold() == device_id.casefold():
            matches.append(device)
    if len(matches) > 1:
        ids = ", ".join(device.address for device in matches[:4])
        raise RuntimeError(f"找到多个 {name}，请在本地配置 transport.device_id：{ids}")
    return matches[0] if matches else None


@asynccontextmanager
async def connect(device):
    from bleak import BleakClient

    wire = None

    def disconnected(_):
        if wire is not None:
            wire.lost = True

    async with BleakClient(device, disconnected_callback=disconnected, services=[BLE_SERVICE_UUID], timeout=12) as client:
        wire = BleTransport(client)
        service = client.services.get_service(BLE_SERVICE_UUID)
        rx = service.get_characteristic(BLE_RX_UUID) if service else None
        tx = service.get_characteristic(BLE_TX_UUID) if service else None
        if not rx or "write" not in rx.properties or not tx or "notify" not in tx.properties:
            raise RuntimeError("设备缺少 StudyHub 的 BLE 写入或通知特征")
        await client.start_notify(tx, wire.notification)
        try:
            yield wire
        finally:
            wire.lost = True
