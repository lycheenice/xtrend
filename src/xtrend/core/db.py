from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from xtrend.core.models import Event, Person, Post, Task

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
  id TEXT PRIMARY KEY,
  author_handle TEXT NOT NULL,
  author_name TEXT,
  text TEXT NOT NULL,
  url TEXT NOT NULL,
  posted_at INTEGER NOT NULL,
  fetched_at INTEGER NOT NULL,
  lang TEXT,
  media_json TEXT,
  metrics_json TEXT,
  raw_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_posts_posted_at ON posts(posted_at);
CREATE INDEX IF NOT EXISTS idx_posts_author ON posts(author_handle);

CREATE TABLE IF NOT EXISTS people (
  handle TEXT PRIMARY KEY,
  display_name TEXT,
  category TEXT NOT NULL,
  weight INTEGER DEFAULT 1,
  active INTEGER DEFAULT 1,
  added_at INTEGER,
  added_by TEXT
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category TEXT NOT NULL,
  topic_key TEXT NOT NULL,
  summary TEXT,
  signal_score REAL DEFAULT 0,
  core_people TEXT,
  evidence_posts TEXT,
  refs_json TEXT,
  status TEXT DEFAULT 'open',
  created_at INTEGER,
  updated_at INTEGER
);
CREATE INDEX IF NOT EXISTS idx_events_cat_upd ON events(category, updated_at);
CREATE INDEX IF NOT EXISTS idx_events_status ON events(status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_events_cat_topic ON events(category, topic_key);

CREATE TABLE IF NOT EXISTS redalerts (
  event_id INTEGER PRIMARY KEY REFERENCES events(id),
  triggered_at INTEGER,
  trigger_rule TEXT,
  core_people TEXT,
  notified_at INTEGER,
  research_task_id INTEGER
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  payload_json TEXT,
  status TEXT DEFAULT 'pending',
  source TEXT,
  created_at INTEGER,
  started_at INTEGER,
  finished_at INTEGER,
  error TEXT,
  result_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

CREATE TABLE IF NOT EXISTS budget_ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at INTEGER NOT NULL,
  provider TEXT NOT NULL,
  category TEXT NOT NULL,
  units REAL NOT NULL,
  cost_usd REAL NOT NULL,
  task_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_ledger_at ON budget_ledger(at);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def upsert_post(conn: sqlite3.Connection, p: Post) -> None:
    conn.execute(
        """
        INSERT INTO posts (id, author_handle, author_name, text, url,
                           posted_at, fetched_at, lang, media_json, metrics_json, raw_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          metrics_json = excluded.metrics_json,
          fetched_at = excluded.fetched_at
        """,
        (
            p.id,
            p.author_handle,
            p.author_name,
            p.text,
            p.url,
            p.posted_at,
            p.fetched_at,
            p.lang,
            json.dumps(p.media),
            json.dumps(p.metrics),
            json.dumps(p.raw),
        ),
    )


def get_post(conn: sqlite3.Connection, post_id: str) -> Post | None:
    row = conn.execute(
        "SELECT id, author_handle, author_name, text, url, posted_at, fetched_at, lang, "
        "media_json, metrics_json, raw_json FROM posts WHERE id=?",
        (post_id,),
    ).fetchone()
    if not row:
        return None
    return Post(
        id=row[0],
        author_handle=row[1],
        author_name=row[2],
        text=row[3],
        url=row[4],
        posted_at=row[5],
        fetched_at=row[6],
        lang=row[7],
        media=json.loads(row[8] or "{}"),
        metrics=json.loads(row[9] or "{}"),
        raw=json.loads(row[10] or "{}"),
    )


def seed_people(conn: sqlite3.Connection, people: list[Person]) -> None:
    now = int(time.time())
    for p in people:
        conn.execute(
            """
            INSERT INTO people (handle, display_name, category, weight, active, added_at, added_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(handle) DO UPDATE SET
              category=excluded.category, weight=excluded.weight, active=excluded.active
            """,
            (
                p.handle,
                p.display_name,
                p.category,
                p.weight,
                1 if p.active else 0,
                p.added_at or now,
                p.added_by,
            ),
        )


def list_active_people(conn: sqlite3.Connection) -> list[Person]:
    rows = conn.execute(
        "SELECT handle, display_name, category, weight, active, added_at, added_by "
        "FROM people WHERE active=1 ORDER BY weight DESC, handle"
    ).fetchall()
    return [
        Person(
            handle=r[0],
            display_name=r[1],
            category=r[2],
            weight=r[3],
            active=bool(r[4]),
            added_at=r[5],
            added_by=r[6],
        )
        for r in rows
    ]


def insert_event(conn: sqlite3.Connection, e: Event) -> int:
    now = int(time.time())
    cur = conn.execute(
        """
        INSERT INTO events (category, topic_key, summary, signal_score, core_people,
                            evidence_posts, refs_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(category, topic_key) DO UPDATE SET
          summary=excluded.summary,
          signal_score=excluded.signal_score,
          core_people=excluded.core_people,
          evidence_posts=excluded.evidence_posts,
          refs_json=excluded.refs_json,
          updated_at=excluded.updated_at
        RETURNING id
        """,
        (
            e.category,
            e.topic_key,
            e.summary,
            e.signal_score,
            ",".join(e.core_people),
            ",".join(e.evidence_post_ids),
            json.dumps(e.refs),
            e.status,
            e.created_at or now,
            now,
        ),
    )
    return cur.fetchone()[0]


def insert_task(conn: sqlite3.Connection, t: Task) -> int:
    now = int(time.time())
    cur = conn.execute(
        """
        INSERT INTO tasks (kind, payload_json, status, source, created_at)
        VALUES (?, ?, ?, ?, ?) RETURNING id
        """,
        (t.kind, json.dumps(t.payload), t.status, t.source, t.created_at or now),
    )
    return cur.fetchone()[0]


def log_budget(
    conn: sqlite3.Connection,
    *,
    provider: str,
    category: str,
    units: float,
    cost_usd: float,
    task_id: int | None = None,
) -> None:
    conn.execute(
        "INSERT INTO budget_ledger (at, provider, category, units, cost_usd, task_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (int(time.time()), provider, category, units, cost_usd, task_id),
    )


def month_spend(conn: sqlite3.Connection, *, category: str | None = None) -> float:
    month_start = int(time.time()) - 30 * 86400
    if category:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM budget_ledger WHERE at >= ? AND category = ?",
            (month_start, category),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM budget_ledger WHERE at >= ?",
            (month_start,),
        ).fetchone()
    return float(row[0])
