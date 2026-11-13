"""Persistent write admission, acknowledgements and opt-in vocabulary outbox."""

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
            self._connection.execute("""CREATE TABLE IF NOT EXISTS vocabulary_pending (
                endpoint TEXT NOT NULL, word TEXT NOT NULL, translation_zh TEXT NOT NULL,
                status TEXT NOT NULL, reviewed_at_ms INTEGER NOT NULL, operation_id TEXT NOT NULL,
                PRIMARY KEY (endpoint, word)
            )""")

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

    def transition(self, operation_id: str, state: str, result: dict, *, vocabulary: dict | None = None, vocabulary_batch=None):
        allowed = {
            "PREPARED": {"DISPATCHED", "FAILED"},
            "DISPATCHED": {"CONFIRMED", "FAILED", "UNKNOWN"},
        }
        with self._lock, self._connection:
            current = self.get(operation_id)
            if (not current or state not in allowed.get(current["state"], set())
                    or ((vocabulary is not None or vocabulary_batch is not None) and state != "CONFIRMED")):
                raise OperationConflict("Invalid operation transition")
            self._connection.execute(
                "UPDATE operations SET state=?,result=? WHERE id=?",
                (state, json.dumps(result, ensure_ascii=False), operation_id),
            )
            for vocabulary in ([vocabulary] if vocabulary is not None else []) + (vocabulary_batch or []):
                self._connection.execute(
                    """INSERT INTO vocabulary_pending
                    (endpoint, word, translation_zh, status, reviewed_at_ms, operation_id)
                    VALUES (:endpoint, :word, :translation_zh, :status, :reviewed_at_ms, :operation_id)
                    ON CONFLICT(endpoint, word) DO UPDATE SET translation_zh=excluded.translation_zh,
                    status=excluded.status, reviewed_at_ms=excluded.reviewed_at_ms, operation_id=excluded.operation_id
                    WHERE (excluded.reviewed_at_ms, excluded.operation_id) >
                          (vocabulary_pending.reviewed_at_ms, vocabulary_pending.operation_id)""",
                    {**vocabulary, "operation_id": operation_id},
                )

    def next_vocabulary(self, endpoint: str) -> dict | None:
        with self._lock:
            cursor = self._connection.execute(
                """SELECT word, translation_zh, status, reviewed_at_ms, operation_id
                FROM vocabulary_pending WHERE endpoint=?
                ORDER BY reviewed_at_ms, operation_id LIMIT 1""", (endpoint,),
            )
            row = cursor.fetchone()
            return dict(zip((column[0] for column in cursor.description), row)) if row else None

    def acknowledge_vocabulary(self, endpoint: str, word: str, operation_id: str):
        # An in-flight upload can finish after a newer rating was queued.
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM vocabulary_pending WHERE endpoint=? AND word=? AND operation_id=?",
                (endpoint, word, operation_id),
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
