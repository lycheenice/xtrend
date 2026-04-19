from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from xtrend.adapters.x_source import XSource
from xtrend.core import db, dedup


def run_harvest(
    conn: sqlite3.Connection,
    source: XSource,
    *,
    since: int,
    raw_dir: Path,
    max_per_person: int = 50,
) -> int:
    raw_dir.mkdir(parents=True, exist_ok=True)
    people = db.list_active_people(conn)
    all_posts = []
    for p in people:
        try:
            batch = source.fetch_user_timeline(
                p.handle, since=since, limit=max_per_person
            )
            all_posts.extend(batch)
        except Exception as e:
            print(f"[harvest] fetch failed for @{p.handle}: {e}")
    uniq = dedup.dedup_posts(all_posts)

    day = datetime.now().strftime("%Y-%m-%d")
    raw_file = raw_dir / f"{day}.jsonl"
    with raw_file.open("a", encoding="utf-8") as f:
        for p in uniq:
            f.write(p.model_dump_json() + "\n")

    new_count = 0
    for p in uniq:
        before = db.get_post(conn, p.id)
        db.upsert_post(conn, p)
        if before is None:
            new_count += 1
    return new_count
