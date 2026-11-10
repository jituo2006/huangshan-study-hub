"""Fault-injection fixtures only; these tests are not real Anki acceptance."""

import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from studyhub import __version__
from studyhub.anki_runtime import AnkiRuntime
from studyhub.protocol import encode_frame
from studyhub.services.anki import AnkiClient, AnkiError, ReviewSession, card_text
from studyhub.services.vocabulary import upload, vocabulary_record
from studyhub.storage.operations import OperationJournal


VOCAB_ENDPOINT = "https://example.invalid/v1/vocabulary"


def card(number="100", text="algorithm", answer="算法"):
    return {
        "active": True, "card": {"id": number, "deck": {"name": "StudyHub-Test"}},
        "rendered": {"questionHtml": text, "answerHtml": text + '<hr id="answer">' + answer},
        "side": "question", "stateToken": "token-" + number,
        "answers": [{"rating": r, "label": "1d"} for r in ["again", "hard", "good", "easy"]],
    }


class FakeRpc:
    def __init__(self):
        self.current = card()
        self.writes = 0
        self.lose_confirmation = False
        self.fail_next_read = False
        self.read_failed = False
        self.reject_answer = False
        self.swap_after_guard = False
        self.tokens = {"token-100": "100"}

    async def call(self, method, **params):
        if method == "collection.get":
            return {"session": "collection-1", "profile": "test-only"}
        if method == "decks.list":
            return [{"name": "StudyHub-Test"}]
        if method == "reviewer.get":
            if self.read_failed:
                raise AnkiError("SERVICE_UNAVAILABLE", "fixture read failed")
            self.tokens[self.current["stateToken"]] = self.current["card"]["id"]
            return copy.deepcopy(self.current)
        if method == "reviewer.showAnswer":
            self.current["side"] = "answer"
            return {"changed": True}
        raise AssertionError(method)

    async def operation(self, method, **params):
        if method == "application.navigate":
            self.current["side"] = "question"
            return {"changed": True}
        if method != "reviewer.answer":
            raise AssertionError(method)
        if self.swap_after_guard:
            self.current = card("200")
        if self.tokens.get(params["stateToken"]) != self.current["card"]["id"]:
            raise AnkiError("STALE_OBJECT", "fixture token conflict")
        if self.reject_answer:
            raise AnkiError("REJECTED", "fixture veto")
        if params.get("on_handle"):
            params["on_handle"]("remote-1")
        old = self.current["card"]["id"]
        self.writes += 1
        self.current = card(str(int(old) + 1), "next question", "next answer")
        if self.lose_confirmation:
            raise AnkiError("RESULT_UNKNOWN", "fixture lost reply", uncertain=True, handle="remote-1")
        if self.fail_next_read:
            self.read_failed = True
        return {"cardId": old, "reviewId": str(1794153529828 + self.writes)}


class ReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "operations.sqlite3"
        self.rpc = FakeRpc()
        self.store = OperationJournal(self.path)
        self.runtime = AnkiRuntime(ReviewSession(self.rpc, "StudyHub-Test"), self.store)

    async def asyncTearDown(self):
        self.store.close()
        self.directory.cleanup()

    async def send(self, op, payload=None, operation_id=None):
        return await self.runtime.handle(self.runtime.request(op, payload, operation_id=operation_id))

    def args(self):
        view = self.runtime.review.view()
        return {key: view[key] for key in ("review_session", "card_id", "card_revision")}

    async def answer_side(self):
        await self.send("anki.start")
        return await self.send("anki.reveal", self.args())

    async def test_question_does_not_expose_answer_or_backend_token(self):
        result = await self.send("anki.start")
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("answer", result["payload"]["view"])
        self.assertNotIn("算法", json.dumps(result, ensure_ascii=False))
        self.assertNotIn("token-100", json.dumps(result))

    async def test_reveal_grade_and_duplicate_operation(self):
        result = await self.answer_side()
        self.assertEqual(result["payload"]["view"]["answer"], "算法")
        payload = {**self.args(), "rating": 3}
        result = await self.send("anki.grade", payload, "op-1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["payload"]["view"]["state"], "question")
        self.assertEqual(self.runtime.review.confirmed_count, 1)
        repeat = await self.send("anki.grade", payload, "op-1")
        self.assertTrue(repeat["payload"]["result"]["replayed"])
        self.assertEqual(self.rpc.writes, 1)
        self.assertEqual(self.runtime.review.confirmed_count, 1)

    async def test_cached_reveal_and_grade_are_one_device_request(self):
        await self.send("anki.start")
        request = self.runtime.request("anki.grade", {
            **self.args(), "rating": 3, "reveal_before_grade": True,
        }, operation_id="op-prefetched")
        unsupported = await self.runtime.handle(request)
        self.assertEqual(unsupported["error"]["code"], "INVALID_PARAMS")
        self.assertEqual(self.rpc.current["side"], "question")
        self.assertEqual(self.rpc.writes, 0)

        result = await self.runtime.handle(request, cached_answer=True)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["payload"]["view"]["card_id"], "101")
        self.assertEqual(self.store.get("op-prefetched")["state"], "CONFIRMED")
        repeat = await self.runtime.handle(request, cached_answer=True)
        self.assertTrue(repeat["payload"]["result"]["replayed"])
        self.assertEqual(self.rpc.writes, 1)

    async def test_changed_parameters_cannot_reuse_operation_id(self):
        await self.answer_side()
        payload = {**self.args(), "rating": 3}
        await self.send("anki.grade", payload, "op-1")
        result = await self.send("anki.grade", {**payload, "rating": 4}, "op-1")
        self.assertEqual(result["error"]["code"], "OPERATION_CONFLICT")
        self.assertEqual(self.rpc.writes, 1)

    async def test_stale_card_and_invalid_rating_never_write(self):
        await self.answer_side()
        # Distinct valid operation identifiers; malformed values are in the payload only.
        for index, change in enumerate(({"card_id": "old"}, {"rating": True}, {"rating": 9})):
            result = await self.send("anki.grade", {**self.args(), "rating": 3, **change}, f"op-{index}")
            self.assertEqual(result["status"], "error")
        self.assertEqual(self.rpc.writes, 0)

    async def test_backend_state_token_closes_check_then_write_race(self):
        await self.answer_side()
        self.rpc.swap_after_guard = True
        result = await self.send("anki.grade", {**self.args(), "rating": 3}, "op-1")
        self.assertEqual(result["error"]["code"], "STALE_OBJECT")
        self.assertEqual(self.rpc.writes, 0)

    async def test_different_opaque_handles_for_same_state_are_not_false_stale(self):
        await self.send("anki.start")
        self.rpc.current["stateToken"] = "second-handle-for-same-card"
        result = await self.send("anki.reveal", self.args())
        self.assertEqual(result["status"], "ok")
        self.rpc.current["stateToken"] = "third-handle-for-same-card"
        result = await self.send("anki.grade", {**self.args(), "rating": 3}, "op-1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(self.rpc.writes, 1)

    async def test_lost_confirmation_freezes_and_survives_restart(self):
        self.runtime.vocabulary_endpoint = VOCAB_ENDPOINT
        await self.answer_side()
        payload = {**self.args(), "rating": 3}
        self.rpc.lose_confirmation = True
        result = await self.send("anki.grade", payload, "op-1")
        self.assertEqual(result["status"], "unknown")
        self.assertEqual(self.runtime.review.state, "unknown")
        self.assertEqual(self.store.get("op-1")["state"], "UNKNOWN")
        self.assertIsNone(self.store.next_vocabulary(VOCAB_ENDPOINT))
        await self.send("anki.grade", payload, "op-1")
        self.assertEqual(self.rpc.writes, 1)
        self.store.close()
        self.store = OperationJournal(self.path)
        self.runtime = AnkiRuntime(ReviewSession(self.rpc, "StudyHub-Test"), self.store)
        self.assertEqual((await self.send("anki.start"))["status"], "unknown")
        await self.send("anki.end", {"acknowledge_unknown": True})
        self.assertFalse(self.store.has_unresolved())
        self.assertEqual(self.store.get("op-1")["state"], "UNKNOWN")
        self.assertTrue(self.store.get("op-1")["acknowledged"])

    async def test_next_card_read_failure_does_not_erase_confirmed_write(self):
        await self.answer_side()
        payload = {**self.args(), "rating": 3}
        self.rpc.fail_next_read = True
        result = await self.send("anki.grade", payload, "op-1")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["payload"]["view"]["state"], "error")
        self.assertEqual(self.store.get("op-1")["state"], "CONFIRMED")
        await self.send("anki.grade", payload, "op-1")
        self.assertEqual(self.rpc.writes, 1)

    async def test_vocabulary_keeps_latest_confirmed_word_and_survives_restart(self):
        self.runtime.vocabulary_endpoint = VOCAB_ENDPOINT
        self.rpc.current = card(text="Algorithm")
        await self.answer_side()
        first_payload = {**self.args(), "rating": 1}
        await self.send("anki.grade", first_payload, "op:first")
        first = self.store.next_vocabulary(VOCAB_ENDPOINT)
        self.assertEqual(first, {
            "word": "algorithm", "translation_zh": "算法", "status": "forgotten",
            "reviewed_at_ms": 1794153529829, "operation_id": "op:first",
        })
        await self.send("anki.end", {"review_session": self.runtime.review.review_session})
        self.rpc.current = card("101", text="algorithm", answer="演算法")
        await self.answer_side()
        await self.send("anki.grade", {**self.args(), "rating": 3}, "op:second")
        await self.send("anki.grade", first_payload, "op:first")
        self.store.acknowledge_vocabulary(VOCAB_ENDPOINT, first["word"], first["operation_id"])

        self.store.close()
        self.store = OperationJournal(self.path)
        latest = self.store.next_vocabulary(VOCAB_ENDPOINT)
        self.assertEqual(latest, {
            "word": "algorithm", "translation_zh": "演算法", "status": "familiar",
            "reviewed_at_ms": 1794153529830, "operation_id": "op:second",
        })
        self.assertIsNone(self.store.next_vocabulary("https://other.invalid/v1/vocabulary"))
        self.store.acknowledge_vocabulary(VOCAB_ENDPOINT, latest["word"], latest["operation_id"])
        self.assertIsNone(self.store.next_vocabulary(VOCAB_ENDPOINT))
        self.assertEqual(self.rpc.writes, 2)

    async def test_veto_is_failed_not_confirmed(self):
        await self.answer_side()
        self.rpc.reject_answer = True
        result = await self.send("anki.grade", {**self.args(), "rating": 3}, "op-1")
        self.assertEqual(result["status"], "error")
        self.assertEqual(self.store.get("op-1")["state"], "FAILED")
        self.assertEqual(self.runtime.review.confirmed_count, 0)

    async def test_response_with_maximum_text_stays_within_wire_limit(self):
        self.rpc.current = card(text="q" * 1024, answer="a" * 1024)
        result = await self.answer_side()
        self.assertLessEqual(len(encode_frame(result)), 4096)

    async def test_dispatched_at_crash_becomes_unknown(self):
        self.store.prepare("crashed", "anki.grade", {"card_id": "100"})
        self.store.transition("crashed", "DISPATCHED", {})
        self.store.close()
        self.store = OperationJournal(self.path)
        self.assertEqual(self.store.get("crashed")["state"], "UNKNOWN")


class VocabularyUploadTests(unittest.TestCase):
    def test_upload_identifies_the_bridge_instead_of_using_urllib_default(self):
        with patch("studyhub.services.vocabulary.build_opener") as build_opener:
            opener = build_opener.return_value
            opener.open.return_value = io.BytesIO(b'{"operation_id":"op-1"}')
            upload(VOCAB_ENDPOINT, "0" * 64, {"operation_id": "op-1"})
            request = opener.open.call_args.args[0]
            self.assertEqual(request.get_header("User-agent"), f"StudyHub-Vocabulary/{__version__}")


class TextTests(unittest.TestCase):
    def test_vocabulary_normalizes_headwords_and_requires_a_chinese_answer(self):
        for rating, status in ((1, "forgotten"), (2, "unsure"), (3, "familiar"), (4, "familiar")):
            record = vocabulary_record(" Ｄｏｎ’ｔ ", " 不要 ", rating, "1794153529829")
            self.assertEqual((record["word"], record["translation_zh"], record["status"]), ("don't", "不要", status))
        for word, answer, timestamp in (
            ("what is it", "中文", "1794153529829"),
            ("algorithm", "a procedure", "1794153529829"),
            ("algorithm", "算法", None),
        ):
            self.assertIsNone(vocabulary_record(word, answer, 3, timestamp))

    def test_markup_and_answer_separator(self):
        self.assertEqual(card_text("<style>.a{}</style><b>word</b><br>example &amp; usage"), "word\nexample & usage")
        self.assertEqual(card_text('word<hr id="answer">词义', answer_only=True), "词义")

    def test_unsupported_or_oversized_content_is_explicit(self):
        for html in ('<img src="x">', '[sound:x.mp3]', '<span class="cloze">text</span>', "a" * 1025):
            with self.subTest(html=html[:30]), self.assertRaises(AnkiError):
                card_text(html)


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_operation_waits_for_completion_and_sends_write_once(self):
        class Scripted(AnkiClient):
            def __init__(self):
                super().__init__("http://127.0.0.1:8765")
                self.sent, self.polls = 0, 0

            async def call(self, method, **params):
                if method == "reviewer.answer":
                    self.sent += 1
                    return {"operationId": "remote"}
                self.polls += 1
                return {"state": "running"} if self.polls == 1 else {"state": "succeeded", "result": {"reviewId": "r1"}}
        client = Scripted()
        self.assertEqual(await client.operation("reviewer.answer", write=True), {"reviewId": "r1"})
        self.assertEqual(client.sent, 1)
        self.assertEqual(client.polls, 2)

    async def test_http_response_id_is_checked_and_invalid_write_is_uncertain(self):
        class Opener:
            def open(self, request, timeout):
                return io.BytesIO(b'{"jsonrpc":"2.0","id":"wrong","result":true}')
        client = AnkiClient("http://127.0.0.1:8765")
        client._opener = Opener()
        with self.assertRaises(AnkiError) as caught:
            await client.call("reviewer.answer", write=True)
        self.assertTrue(caught.exception.uncertain)

    async def test_non_local_endpoint_is_rejected(self):
        with self.assertRaises(AnkiError):
            AnkiClient("http://example.com")


if __name__ == "__main__":
    unittest.main()
