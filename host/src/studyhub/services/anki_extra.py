"""Call the local companion's native Custom Study action; never retry writes."""
import asyncio
import json
from urllib.request import Request, build_opener, ProxyHandler
from .anki import AnkiError


def native_key(path):
    try: key = path.read_text().strip()
    except OSError: key = ""
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise AnkiError("CONFIG_REQUIRED", "Restart Anki with scripts/run_anki_sandbox.py to enable +10.")
    return key


async def extend_today(deck, operation_id, key):
    def send():
        req = Request("http://127.0.0.1:8766/extend-today",
                      data=json.dumps(dict(deck=deck, operation_id=operation_id)).encode(),
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=12) as reply:
                raw = reply.read(4097)
            if len(raw) > 4096: raise ValueError()
            body = json.loads(raw)
            if body.get("operation_id") != operation_id: raise ValueError()
            if body.get("error"):
                raise AnkiError(body["error"], "Anki could not extend today. Check the Mac.",
                                uncertain=body["error"] == "RESULT_UNKNOWN")
            if body.get("added_today") != 10: raise ValueError()
            return body
        except AnkiError: raise
        except (OSError, ValueError, AttributeError):
            raise AnkiError("RESULT_UNKNOWN", "Check today's Anki limit on Mac. Do not repeat +10.", uncertain=True) from None
    return await asyncio.to_thread(send)
