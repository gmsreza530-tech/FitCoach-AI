import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def database_path() -> str:
    return os.getenv("GMS_DB_PATH", "data/gms_ai.db")


def connect() -> sqlite3.Connection:
    path = Path(database_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            task TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            result_json TEXT,
            error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_status_created ON tasks(status, created_at);
        CREATE TABLE IF NOT EXISTS scheduler_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """)


def enqueue_task(task: str, max_attempts: int = 3) -> str:
    if not task.strip():
        raise ValueError("Task cannot be empty.")
    task_id = str(uuid.uuid4())
    now = utc_now()
    with connect() as conn:
        conn.execute(
            """INSERT INTO tasks(id,task,status,max_attempts,created_at,updated_at)
               VALUES(?,?,'queued',?,?,?)""",
            (task_id, task.strip(), max(1, min(max_attempts, 5)), now, now),
        )
    return task_id


def claim_task() -> dict[str, Any] | None:
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM tasks WHERE status='queued' ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            conn.commit()
            return None
        now = utc_now()
        conn.execute(
            "UPDATE tasks SET status='running', attempts=attempts+1, started_at=?, updated_at=? WHERE id=?",
            (now, now, row["id"]),
        )
        conn.commit()
        item = dict(row)
        item["attempts"] += 1
        return item
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def complete_task(task_id: str, result: dict[str, Any]) -> None:
    now = utc_now()
    with connect() as conn:
        conn.execute(
            "UPDATE tasks SET status='succeeded', result_json=?, error=NULL, updated_at=?, finished_at=? WHERE id=?",
            (json.dumps(result, ensure_ascii=False, default=str), now, now, task_id),
        )


def fail_task(task: dict[str, Any], error: str) -> None:
    now = utc_now()
    retry = task["attempts"] < task["max_attempts"]
    with connect() as conn:
        conn.execute(
            """UPDATE tasks SET status=?, error=?, updated_at=?, finished_at=?
               WHERE id=?""",
            ("queued" if retry else "failed", error[:4000], now, None if retry else now, task["id"]),
        )


def get_task(task_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["result"] = json.loads(item.pop("result_json")) if item.get("result_json") else None
    return item


def list_tasks(limit: int = 50) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id,task,status,attempts,max_attempts,error,created_at,updated_at,finished_at FROM tasks ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    return [dict(row) for row in rows]
