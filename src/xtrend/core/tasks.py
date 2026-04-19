from __future__ import annotations

import json
import sqlite3
import time

from xtrend.core.models import Task


def enqueue(conn: sqlite3.Connection, t: Task) -> int:
    now = int(time.time())
    cur = conn.execute(
        "INSERT INTO tasks (kind, payload_json, status, source, created_at) "
        "VALUES (?, ?, 'pending', ?, ?) RETURNING id",
        (t.kind, json.dumps(t.payload), t.source, now),
    )
    return cur.fetchone()[0]


def pop_pending(conn: sqlite3.Connection, *, limit: int = 10) -> list[Task]:
    now = int(time.time())
    rows = conn.execute(
        "SELECT id, kind, payload_json, status, source, created_at "
        "FROM tasks WHERE status='pending' "
        "ORDER BY created_at LIMIT ?",
        (limit,),
    ).fetchall()
    out: list[Task] = []
    for r in rows:
        conn.execute(
            "UPDATE tasks SET status='running', started_at=? WHERE id=?",
            (now, r[0]),
        )
        out.append(
            Task(
                id=r[0],
                kind=r[1],
                payload=json.loads(r[2] or "{}"),
                status="running",
                source=r[4],
                created_at=r[5],
            )
        )
    return out


def mark_done(conn: sqlite3.Connection, task_id: int, *, result: dict) -> None:
    conn.execute(
        "UPDATE tasks SET status='done', finished_at=?, result_json=? WHERE id=?",
        (int(time.time()), json.dumps(result), task_id),
    )


def mark_failed(conn: sqlite3.Connection, task_id: int, *, error: str) -> None:
    conn.execute(
        "UPDATE tasks SET status='failed', finished_at=?, error=? WHERE id=?",
        (int(time.time()), error, task_id),
    )
