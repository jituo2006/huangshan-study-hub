"""Loopback companion for Anki's native +10 new cards today action."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import json
from pathlib import Path
import re
import threading
import aqt
from aqt import gui_hooks
from aqt.operations.scheduling import custom_study
from anki.scheduler.base import CustomStudyRequest

server = None
completed = {}


def start():
    global server
    if server: return
    key = (Path(__file__).parent / "secret.local").read_text().strip()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def reply(self, body, status=200):
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            try: self.wfile.write(raw)
            except OSError: pass
        def do_POST(self):
            if (self.path != "/extend-today" or self.headers.get("Host") != "127.0.0.1:8766"
                    or self.headers.get("Origin") is not None
                    or not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + key)):
                return self.reply({}, 403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024: raise ValueError()
                body = json.loads(self.rfile.read(size))
                if set(body) != {"deck", "operation_id"}: raise ValueError()
                deck, op = body["deck"], body["operation_id"]
                if not isinstance(deck, str) or not 0 < len(deck) <= 128: raise ValueError()
                if not isinstance(op, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,96}", op): raise ValueError()
            except (ValueError, TypeError, KeyError): return self.reply({}, 400)
            done, result = threading.Event(), {"operation_id": op}
            def execute():
                if op in completed:
                    result.update(completed[op]);done.set();return
                mw = aqt.mw
                if not mw.col or getattr(mw, "_background_op_count", 0):
                    result["error"] = "BUSY";done.set();return
                native_deck = mw.col.decks.by_name(deck)
                if not native_deck or native_deck.get("dyn"):
                    result["error"] = "NOT_FOUND";done.set();return
                def finish(error=None):
                    result.update({"error": "RESULT_UNKNOWN"} if error else {"added_today": 10})
                    completed[op] = dict(result)
                    done.set()
                custom_study(parent=mw, request=CustomStudyRequest(
                    deck_id=native_deck["id"], new_limit_delta=10
                )).success(lambda _: finish()).failure(finish).run_in_background()
            aqt.mw.taskman.run_on_main(execute)
            if not done.wait(10): result["error"] = "RESULT_UNKNOWN"
            self.reply(result)
    try: server = HTTPServer(("127.0.0.1", 8766), Handler)
    except OSError:
        print("StudyHub +10 companion unavailable: port 8766 is occupied.");return
    threading.Thread(target=server.serve_forever, daemon=True).start()


gui_hooks.profile_did_open.append(start)
