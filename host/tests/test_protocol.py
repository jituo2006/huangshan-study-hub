import copy
import json
from pathlib import Path
import random
import unittest

from studyhub.protocol import (
    EVENT_OPERATIONS, MAX_FRAME_BYTES, REQUEST_OPERATIONS,
    FrameDecoder, ProtocolError, encode_frame,
)

ROOT = Path(__file__).resolve().parents[2]


def request():
    return {
        "v": 1, "type": "request", "session": "s-1", "request_id": "r-1",
        "op": "system.hello", "payload": {"text": "中文词卡\n下一行"},
    }


class ProtocolTests(unittest.TestCase):
    def test_bytewise_utf8_and_escaped_newline(self):
        message = request()
        decoder = FrameDecoder()
        received = []
        for byte in encode_frame(message):
            received.extend(decoder.feed(bytes([byte]), now=0))
        self.assertEqual(received, [message])
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_multiple_frames_and_blank_delimiter(self):
        frame = encode_frame(request())
        self.assertEqual(FrameDecoder().feed(b"\n" + frame + frame), [request(), request()])

    def test_randomized_fragment_boundaries(self):
        original = request()
        data = encode_frame(original) * 3
        for seed in range(20):
            rng = random.Random(seed)
            decoder = FrameDecoder()
            received = []
            offset = 0
            while offset < len(data):
                size = rng.randint(1, 23)
                received.extend(decoder.feed(data[offset:offset + size], now=0))
                offset += size
            self.assertEqual(received, [original] * 3)

    def test_exact_byte_limit_includes_lf(self):
        message = request()
        message["payload"] = {"text": ""}
        overhead = len(encode_frame(message))
        message["payload"]["text"] = "a" * (MAX_FRAME_BYTES - overhead)
        frame = encode_frame(message)
        self.assertEqual(len(frame), MAX_FRAME_BYTES)
        self.assertEqual(FrameDecoder().feed(frame), [message])
        message["payload"]["text"] += "a"
        with self.assertRaises(ProtocolError):
            encode_frame(message)

    def test_oversize_stream_stays_bounded_and_recovers(self):
        decoder = FrameDecoder()
        self.assertEqual(decoder.feed(b"x" * (MAX_FRAME_BYTES * 3)), [])
        self.assertEqual(decoder.buffered_bytes, 0)
        self.assertEqual(decoder.rejected_frames, 1)
        self.assertEqual(decoder.feed(b"tail\n" + encode_frame(request())), [request()])

    def test_invalid_utf8_json_and_duplicate_key_recover(self):
        frame = encode_frame(request())
        duplicate = frame.replace(b'"v":1', b'"v":1,"v":1')
        decoder = FrameDecoder()
        self.assertEqual(decoder.feed(b"\xff\nnot-json\n" + duplicate + frame), [request()])
        self.assertEqual(decoder.rejected_frames, 3)

    def test_partial_timeout_without_new_data(self):
        decoder = FrameDecoder()
        decoder.feed(b'{"v":', now=10)
        self.assertFalse(decoder.expire(now=12.99))
        self.assertTrue(decoder.expire(now=13))
        self.assertEqual(decoder.buffered_bytes, 0)
        self.assertEqual(decoder.feed(b"1}\n" + encode_frame(request()), now=14), [request()])

    def test_reset_discards_previous_partial(self):
        decoder = FrameDecoder()
        decoder.feed(b'{"unfinished":')
        decoder.reset()
        self.assertEqual(decoder.feed(encode_frame(request())), [request()])

    def test_invalid_envelopes_rejected(self):
        mutations = [
            {"v": True}, {"v": 2}, {"type": "other"}, {"session": ""},
            {"session": "中文"}, {"op": "run.shell"}, {"op": []},
            {"request_id": 123}, {"payload": []}, {"unexpected": 1},
            {"status": "ok"},
        ]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                message = request()
                message.update(mutation)
                with self.assertRaises(ProtocolError):
                    encode_frame(message)

    def test_write_requires_operation_id(self):
        message = request()
        message["op"] = "anki.grade"
        with self.assertRaises(ProtocolError):
            encode_frame(message)
        message["operation_id"] = "op-1"
        self.assertEqual(FrameDecoder().feed(encode_frame(message)), [message])

    def test_error_response_requires_structured_error(self):
        message = request()
        message.update(type="response", status="error")
        with self.assertRaises(ProtocolError):
            encode_frame(message)
        message["error"] = {"code": "TIMEOUT", "message": "请求超时"}
        self.assertEqual(FrameDecoder().feed(encode_frame(message)), [message])
        message["status"] = "ok"
        with self.assertRaises(ProtocolError):
            encode_frame(message)

    def test_event_cannot_carry_write_or_response_fields(self):
        message = request()
        message.update(type="event", op="snapshot.updated")
        with self.assertRaises(ProtocolError):
            encode_frame(message)
        del message["request_id"]
        self.assertEqual(FrameDecoder().feed(encode_frame(message)), [message])
        message["operation_id"] = "op-1"
        with self.assertRaises(ProtocolError):
            encode_frame(message)

    def test_non_json_values_depth_and_surrogates_rejected(self):
        nested = {}
        for _ in range(20):
            nested = {"next": nested}
        for payload in ({"value": float("nan")}, {1: "value"}, nested, {"text": "\ud800"}):
            message = request()
            message["payload"] = payload
            with self.subTest(kind=type(payload)):
                with self.assertRaises(ProtocolError):
                    encode_frame(message)

    def test_json_non_finite_and_wrong_types_dont_crash_decoder(self):
        frame = encode_frame(request())
        invalid = frame.replace(b'"v":1', b'"v":NaN')
        bad_type = frame.replace(b'"type":"request"', b'"type":{}')
        decoder = FrameDecoder()
        self.assertEqual(decoder.feed(invalid + bad_type + frame), [request()])
        self.assertEqual(decoder.rejected_frames, 2)

    def test_diagnostics_do_not_grow_or_keep_payload(self):
        decoder = FrameDecoder()
        decoder.feed(b"secret-data\n" * 100)
        self.assertEqual(decoder.rejected_frames, 100)
        self.assertEqual(len(decoder.errors), 16)
        self.assertNotIn("secret-data", repr(decoder.errors))

    def test_shared_examples_roundtrip_and_operation_sets_match_schema(self):
        directory = ROOT / "shared/protocol/v1"
        schema = json.loads((directory / "envelope.schema.json").read_text())
        examples = json.loads((directory / "examples.json").read_text())
        self.assertEqual(
            set(schema["properties"]["op"]["enum"]),
            REQUEST_OPERATIONS | EVENT_OPERATIONS,
        )
        for message in examples:
            original = copy.deepcopy(message)
            self.assertEqual(FrameDecoder().feed(encode_frame(message)), [original])
            self.assertEqual(message, original)


if __name__ == "__main__":
    unittest.main()
