"""Persistent write admission and acknowledgements, without card content."""

import hashlib
import json
from pathlib import Path
import sqlite3
import threading


class OperationConflict(ValueError):
    pass


class OperationJournal:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(path, check_same_thread=False)
        with self._connection:
            self._connection.execute("""CREATE TABLE IF NOT EXISTS operations (
                id TEXT PRIMARY KEY, op TEXT NOT NULL, digest TEXT NOT NULL,
                state TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}',
                remote_handle TEXT, acknowledged INTEGER NOT NULL DEFAULT 0
            )""")
            self._connection.execute("UPDATE operations SET state='UNKNOWN' WHERE state='DISPATCHED'")

    def close(self):
        self._connection.close()

    def prepare(self, operation_id: str, op: str, payload: dict) -> dict:
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        with self._lock, self._connection:
            existing = self._connection.execute("SELECT op,digest FROM operations WHERE id=?", (operation_id,)).fetchone()
            if existing:
                if existing != (op, digest):
                    raise OperationConflict("Operation identifier has different parameters")
                return self.get(operation_id)
            self._connection.execute(
                "INSERT INTO operations(id,op,digest,state) VALUES(?,?,?,'PREPARED')", (operation_id, op, digest),
            )
        return self.get(operation_id)

    def transition(self, operation_id: str, state: str, result: dict):
        allowed = {
            "PREPARED": {"DISPATCHED", "FAILED"},
            "DISPATCHED": {"CONFIRMED", "FAILED", "UNKNOWN"},
        }
        with self._lock, self._connection:
            current = self.get(operation_id)
            if not current or state not in allowed.get(current["state"], set()):
                raise OperationConflict("Invalid operation transition")
            self._connection.execute(
                "UPDATE operations SET state=?,result=? WHERE id=?",
                (state, json.dumps(result, ensure_ascii=False), operation_id),
            )

    def set_handle(self, operation_id: str, remote_handle: str):
        with self._lock, self._connection:
            self._connection.execute("UPDATE operations SET remote_handle=? WHERE id=?", (remote_handle, operation_id))

    def get(self, operation_id: str) -> dict | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT id,op,state,result,remote_handle,acknowledged FROM operations WHERE id=?", (operation_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "operation_id": row[0], "op": row[1], "state": row[2], "result": json.loads(row[3]),
            "remote_handle": row[4], "acknowledged": bool(row[5]),
        }

    def has_unresolved(self) -> bool:
        with self._lock:
            return bool(self._connection.execute(
                "SELECT 1 FROM operations WHERE state IN ('UNKNOWN','DISPATCHED') AND acknowledged=0 LIMIT 1"
            ).fetchone())

    def acknowledge_unknown(self):
        # Manual confirmation is recorded without claiming an unknown write succeeded.
        with self._lock, self._connection:
            self._connection.execute("UPDATE operations SET state='UNKNOWN',acknowledged=1 WHERE state IN ('UNKNOWN','DISPATCHED')")
