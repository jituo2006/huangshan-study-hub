"""Loopback-only, read-only Mac view of Anki scheduling and device state."""

import asyncio
from contextlib import asynccontextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading

from .services.anki import AnkiClient
from .services.anki_progress import AnkiProgress


@asynccontextmanager
async def monitor_server(config, port, *, mode):
    loop = asyncio.get_running_loop()
    progress = AnkiProgress(AnkiClient(config.anki_endpoint, api_key=os.environ.get(config.anki_key_env) if config.anki_key_env else None), config.anki_deck)
    link = {"mode": mode, "phase": "waiting" if mode != "monitor" else "read-only"}
    assets = Path(__file__).with_name("web")

    async def state():
        return {**await progress.snapshot(), "link": dict(link)}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, status, data, mime="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in hosts or (origin is not None and origin not in {"http://" + h for h in hosts}):
                return self.reply(403, b"{}")
            if self.path == "/api/progress":
                request = asyncio.run_coroutine_threadsafe(state(), loop)
                try:
                    payload = json.dumps(request.result(timeout=18), ensure_ascii=False).encode()
                except Exception:
                    request.cancel()
                    return self.reply(503, b'{"error":"Anki progress unavailable"}')
                return self.reply(200, payload)
            if self.path == "/":
                return self.reply(200, (assets / "monitor.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/monitor.js":
                return self.reply(200, (assets / "monitor.js").read_bytes(), "text/javascript; charset=utf-8")
            self.reply(404, b"{}")

        def do_POST(self):
            self.reply(405, b'{"error":"read-only"}')

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"Anki 进度：http://127.0.0.1:{port}（只读）", flush=True)
    try:
        yield link, progress.invalidate
    finally:
        await asyncio.to_thread(server.shutdown)
        server.server_close()
        thread.join(timeout=2)


async def monitor_only(config, port):
    async with monitor_server(config, port, mode="monitor"):
        await asyncio.Event().wait()
