"""Immutable previews and atomic single-submission claims."""

import json
import sqlite3
import uuid
from contextlib import contextmanager

from ..errors import CLIError


class RequestStore:
    def __init__(self, root):
        folder = root / ".agent-state"
        if folder.is_symlink():
            raise CLIError(".agent-state must not be a symlink")
        folder.mkdir(exist_ok=True)
        self.path = folder / "requests.sqlite3"
        if self.path.is_symlink():
            raise CLIError("Request database must not be a symlink")
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    command TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'prepared',
                    task_id TEXT,
                    response TEXT,
                    output TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def prepare(self, provider, command, payload):
        request_id = uuid.uuid4().hex
        with self.connect() as db:
            db.execute(
                "INSERT INTO requests(request_id,provider,command,payload) VALUES(?,?,?,?)",
                (
                    request_id,
                    provider,
                    command,
                    json.dumps(payload, ensure_ascii=False, allow_nan=False),
                ),
            )
        return self.get(request_id)

    def get(self, request_id):
        if not isinstance(request_id, str) or not request_id:
            raise CLIError("request_id must be a non-empty string")
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM requests WHERE request_id=?", (request_id,)).fetchone()
        if row is None:
            raise CLIError("Unknown request_id; prepare a request first")
        result = dict(row)
        result["payload"] = json.loads(result["payload"])
        if result["response"] is not None:
            result["response"] = json.loads(result["response"])
        return result

    def claim(self, request_id):
        with self.connect() as db:
            changed = db.execute(
                "UPDATE requests SET status='submitting' WHERE request_id=? AND status='prepared'",
                (request_id,),
            ).rowcount
        if changed != 1:
            raise CLIError(
                "Request already claimed; never resubmit. Query its task or reconcile manually"
            )

    def accepted(self, request_id, task_id, response):
        with self.connect() as db:
            db.execute(
                "UPDATE requests SET status='submitted',task_id=?,response=? WHERE request_id=?",
                (task_id, json.dumps(response, ensure_ascii=False), request_id),
            )

    def unknown(self, request_id):
        with self.connect() as db:
            db.execute("UPDATE requests SET status='unknown' WHERE request_id=?", (request_id,))

    def downloaded(self, request_id, output):
        with self.connect() as db:
            db.execute("UPDATE requests SET output=? WHERE request_id=?", (output, request_id))

    def list(self):
        with self.connect() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT request_id,provider,command,status,task_id,output,created_at "
                "FROM requests ORDER BY created_at DESC,rowid DESC LIMIT 100"
            ).fetchall()
        return [dict(row) for row in rows]
