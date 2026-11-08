"""Loopback-only browser preview for the future device interaction."""

import asyncio
from concurrent.futures import TimeoutError as FutureTimeout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

from .anki_runtime import build_runtime
from .protocol import MAX_FRAME_BYTES, ProtocolError


def serve(config, *, port: int = 8876):
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    runtime = build_runtime(config)
    assets = Path(__file__).with_name("web")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # Request bodies and card contents must not enter a console log.

        def send(self, status, data, kind="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def trusted(self):
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin in {"http://" + host for host in hosts})

        def do_GET(self):
            if not self.trusted():
                return self.send(403, b'{}')
            if self.path == "/api/state":
                async def state():
                    async with runtime.lock:
                        return runtime.snapshot()
                result = asyncio.run_coroutine_threadsafe(state(), loop).result(timeout=15)
                return self.send(200, json.dumps(result, ensure_ascii=False).encode())
            files = {"/": ("index.html", "text/html; charset=utf-8"), "/preview.js": ("preview.js", "text/javascript; charset=utf-8")}
            if self.path not in files:
                return self.send(404, b'{}')
            filename, kind = files[self.path]
            self.send(200, (assets / filename).read_bytes(), kind)

        def do_POST(self):
            if not self.trusted():
                return self.send(403, b'{}')
            if self.path != "/api/command":
                return self.send(404, b'{}')
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < MAX_FRAME_BYTES or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                    return self.send(413, b'{}')
                self.connection.settimeout(4)
                request = json.loads(self.rfile.read(size))
                result = asyncio.run_coroutine_threadsafe(runtime.handle(request), loop).result(timeout=20)
                return self.send(200, json.dumps(result, ensure_ascii=False).encode())
            except (ValueError, UnicodeError, ProtocolError):
                return self.send(400, b'{"error":"invalid request"}')
            except FutureTimeout:
                # The command is not cancelled or replayed; inspect operation.get afterwards.
                return self.send(504, b'{"error":"result unknown; do not replay writes"}')
            except Exception:
                return self.send(500, b'{"error":"request failed; check local Anki state"}')

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Anki 本地预览：http://127.0.0.1:{port}（电脑 Anki 须保持运行）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout=5)
        runtime.journal.close()
