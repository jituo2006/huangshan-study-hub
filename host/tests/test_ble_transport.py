"""Exercise the real adapter against a local GATT stub, without radio hardware."""

import asyncio
import unittest

from studyhub.protocol import BLE_RX_UUID, FrameDecoder, encode_frame
from studyhub.transports.ble import BleTransport, CHUNK_BYTES, RX_QUEUE_SLOTS


def frame(request_id, text):
    return encode_frame({"v": 1, "type": "request", "session": "test-ble", "request_id": request_id,
                         "op": "system.ping", "payload": {"text": text}})


class GattStub:
    def __init__(self, drop_after=None):
        self.is_connected = True
        self.writes = []
        self.drop_after = drop_after
        self.mtu_size = 247

    async def write_gatt_char(self, uuid, data, *, response):
        await asyncio.sleep(0)  # Make concurrent callers interleave unless locked.
        self.writes.append((uuid, bytes(data), response))
        if self.drop_after == len(self.writes):
            self.is_connected = False


class BleTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_larger_writes_require_negotiation_and_obey_mtu(self):
        client = GattStub()
        wire = BleTransport(client)
        self.assertEqual(wire.write_bytes, 20)
        wire.set_write_limit(244)
        original = frame("large", "a" * 1024)
        await wire.write(original)
        self.assertEqual(len(client.writes), (len(original)+243)//244)
        self.assertEqual(b"".join(data for _, data, _ in client.writes), original)
        self.assertTrue(all(response and len(data)<=244 for _, data, response in client.writes))
        client.mtu_size = 185
        wire.set_write_limit(244)
        self.assertEqual(wire.write_bytes, 182)
        for limit in (20, None, "244", True, 245):
            wire.set_write_limit(limit)
            self.assertEqual(wire.write_bytes, 20)

    async def test_multibyte_frame_over_one_kib_in_each_direction(self):
        client = GattStub()
        wire = BleTransport(client)
        original = frame("long", "黄山派蓝牙 UTF-8\n" * 85)
        self.assertGreater(len(original), 1024)
        await wire.write(original)
        self.assertTrue(all(uuid == BLE_RX_UUID and response and len(data) <= 20
                            for uuid, data, response in client.writes))
        self.assertEqual(b"".join(data for _, data, _ in client.writes), original)
        decoder = FrameDecoder()
        decoded = []
        for offset in range(0, len(original), CHUNK_BYTES):
            wire.notification(None, bytearray(original[offset:offset + CHUNK_BYTES]))
        while not wire.incoming.empty():
            decoded.extend(decoder.feed(await wire.read()))
        self.assertEqual(decoded, FrameDecoder().feed(original))

    async def test_concurrent_frame_writes_cannot_interleave(self):
        client = GattStub()
        wire = BleTransport(client)
        first, second = frame("one", "a" * 100), frame("two", "b" * 100)
        await asyncio.gather(wire.write(first), wire.write(second))
        joined = b"".join(data for _, data, _ in client.writes)
        self.assertIn(joined, (first + second, second + first))
        self.assertEqual(len(FrameDecoder().feed(joined)), 2)

    async def test_disconnect_stops_remaining_fragments_without_replay(self):
        client = GattStub(drop_after=3)
        wire = BleTransport(client)
        original = frame("lost", "a" * 200)
        with self.assertRaises(OSError):
            await wire.write(original)
        self.assertEqual(b"".join(data for _, data, _ in client.writes), original[:60])
        with self.assertRaises(OSError):
            await wire.read()

    async def test_overflow_requires_new_connection_instead_of_parsing_gap(self):
        wire = BleTransport(GattStub())
        for _ in range(RX_QUEUE_SLOTS + 1):
            wire.notification(None, bytearray(b"x"))
        self.assertEqual(wire.incoming.qsize(), RX_QUEUE_SLOTS)
        with self.assertRaises(OSError):
            await wire.read()
