"""Local task list; each edit and replay receipt commit in one SQLite transaction."""
from datetime import datetime
from contextlib import closing
import hashlib
import json
import sqlite3
import threading
from uuid import uuid4
from zoneinfo import ZoneInfo
from .anki import AnkiError


class Todo:
    def __init__(self, path, timezone):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.timezone = path, timezone
        self.lock = threading.Lock()
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS local_tasks (id TEXT PRIMARY KEY,title TEXT NOT NULL,completed INTEGER NOT NULL DEFAULT 0,version INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS local_task_operations (id TEXT PRIMARY KEY,digest TEXT NOT NULL,result TEXT NOT NULL)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=3)
        db.row_factory = sqlite3.Row
        return db

    def _list(self, db, page):
        total, completed = db.execute("SELECT count(*),coalesce(sum(completed),0) FROM local_tasks").fetchone()
        page = min(page, max(0, (total - 1) // 5))
        rows = db.execute("SELECT id,title,completed,version FROM local_tasks ORDER BY completed,created_at,id LIMIT 5 OFFSET ?", (page * 5,)).fetchall()
        return dict(tasks=[{**dict(row), "completed": bool(row["completed"])} for row in rows],
                    page=page, pages=max(1, (total+4)//5), total=total, completed=completed,
                    date=datetime.now(ZoneInfo(self.timezone)).strftime("%A, %b %d"), source="Mac / local tasks")

    def execute(self, op, payload, operation_id=None):
        if op == "todo.list":
            if set(payload) - {"page"} or type(payload.get("page", 0)) is not int or not 0 <= payload.get("page", 0) < 4:
                raise AnkiError("INVALID_PARAMS", "Invalid task page")
        elif op == "todo.create":
            title = payload.get("title")
            if (set(payload) != {"title"} or not isinstance(title, str) or not title.strip()
                    or len(title.strip().encode()) > 256 or any(ord(c) < 32 for c in title)):
                raise AnkiError("INVALID_PARAMS", "Enter a task title (up to 256 bytes).")
        elif op == "todo.complete":
            if (set(payload) != {"task_id", "version", "completed"} or not isinstance(payload["task_id"], str)
                    or type(payload["version"]) is not int or payload["version"] < 1 or type(payload["completed"]) is not bool):
                raise AnkiError("INVALID_PARAMS", "Invalid task update")
        else: raise AnkiError("UNSUPPORTED_OPERATION", "Unsupported task operation")
        digest = hashlib.sha256(json.dumps([op, payload], sort_keys=True).encode()).hexdigest()
        with self.lock:
            db = self._connect()
            try:
                if op == "todo.list": return self._list(db, payload.get("page", 0))
                # Serialize version checks with writes across multiple bridge processes.
                db.execute("BEGIN IMMEDIATE")
                old = db.execute("SELECT digest,result FROM local_task_operations WHERE id=?", (operation_id,)).fetchone()
                if old:
                    if old["digest"] != digest: raise AnkiError("OPERATION_CONFLICT", "Task operation ID conflict")
                    return {**self._list(db, 0), "replayed": True}
                if op == "todo.create":
                    if db.execute("SELECT count(*) FROM local_tasks").fetchone()[0] >= 20:
                        raise AnkiError("LIMIT_REACHED", "This version supports up to 20 tasks.")
                    db.execute("INSERT INTO local_tasks(id,title,created_at) VALUES(?,?,?)",
                               (uuid4().hex, payload["title"].strip(), datetime.now().isoformat()))
                else:
                    changed = db.execute("UPDATE local_tasks SET completed=?,version=version+1 WHERE id=? AND version=?",
                                         (int(payload["completed"]), payload["task_id"], payload["version"]))
                    if changed.rowcount != 1: raise AnkiError("STALE_OBJECT", "Task changed. Refresh the list.")
                result = self._list(db, 0)
                db.execute("INSERT INTO local_task_operations VALUES(?,?,?)", (operation_id, digest, json.dumps({"saved": True})))
                db.commit()
                return result
            finally: db.close()
