"""Derive vocabulary records from confirmed Anki ratings and upload them."""

import asyncio
from http.client import HTTPException
import json
import re
import sqlite3
import unicodedata
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .. import __version__


_WORD = re.compile(r"(?=.{1,64}$)[a-z]+(?:['-][a-z]+)*")
_STATUS_BY_RATING = {1: "forgotten", 2: "unsure", 3: "familiar", 4: "familiar"}


def vocabulary_record(question: str, answer: str, rating: int, review_id) -> dict | None:
    word = unicodedata.normalize("NFKC", question).strip().lower().replace("’", "'")
    translation = answer.strip()
    # Anki v1 uses the native review-log timestamp in milliseconds as its review ID.
    timestamp = str(review_id)
    if (
        not _WORD.fullmatch(word) or not re.fullmatch(r"[1-9][0-9]{12}", timestamp)
        or not any(unicodedata.name(char, "").startswith(("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-"))
                   for char in translation)
    ):
        return None
    return {
        "word": word, "translation_zh": translation, "status": _STATUS_BY_RATING[rating],
        "reviewed_at_ms": int(timestamp),
    }


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class VocabularySyncError(Exception):
    pass


def upload(endpoint: str, token: str, record: dict):
    request = Request(
        endpoint, data=json.dumps(record, ensure_ascii=False).encode("utf-8"), method="PUT",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": f"StudyHub-Vocabulary/{__version__}",
        },
    )
    try:
        with build_opener(_NoRedirect()).open(request, timeout=5) as response:
            reply = response.read(1025)
            if len(reply) <= 1024 and json.loads(reply) == {"operation_id": record["operation_id"]}:
                return
    except HTTPError as exc:
        exc.close()
        raise VocabularySyncError(f"HTTP {exc.code}") from None
    except (OSError, HTTPException):
        raise VocabularySyncError("网络或 TLS 不可用") from None
    except ValueError:
        pass
    raise VocabularySyncError("云端回执无效")


async def sync_vocabulary(journal, endpoint: str, token: str):
    """Acknowledge locally only after a successful, correlated D1 response."""
    last_error = None
    while True:
        record = None
        try:
            record = journal.next_vocabulary(endpoint)
            if not record:
                await asyncio.sleep(1)
                continue
            await asyncio.to_thread(upload, endpoint, token, record)
            journal.acknowledge_vocabulary(endpoint, record["word"], record["operation_id"])
        except (VocabularySyncError, sqlite3.Error) as exc:
            reason = "本地待同步队列暂不可用" if isinstance(exc, sqlite3.Error) else str(exc)
            if reason != last_error:
                last_error = reason
                operation_id = record["operation_id"] if record else "-"
                print(f"词库同步待重试 operation_id={operation_id} reason={reason}", flush=True)
            await asyncio.sleep(15)
        else:
            last_error = None
            print(f"词库同步已确认 operation_id={record['operation_id']}", flush=True)
