from __future__ import annotations

import json
import sqlite3
import time


def find_redalert_candidates(
    conn: sqlite3.Connection,
    *,
    window_hours: int,
    r1_min_people: int,
    r1_min_weight: int,
    r2_min_posts: int,
    r3_likes_threshold: int,
    r3_core_replies: int,
) -> list[dict]:
    now = int(time.time())
    window_start = now - window_hours * 3600

    cands: list[dict] = []

    rows = conn.execute(
        """
        SELECT e.id, e.category, e.topic_key, e.core_people, e.evidence_posts
        FROM events e
        WHERE e.updated_at >= ? AND e.status IN ('open', 'redalert')
        """,
        (window_start,),
    ).fetchall()

    # R1: events in window with >= min_people of weight >= min_weight
    for row in rows:
        eid, cat, tk, people_csv, posts_csv = row
        people = [h for h in (people_csv or "").split(",") if h]
        if len(people) < r1_min_people:
            continue
        weights = conn.execute(
            f"SELECT weight FROM people WHERE handle IN ({','.join(['?'] * len(people))}) AND active=1",
            people,
        ).fetchall()
        if sum(1 for w in weights if w[0] >= r1_min_weight) >= r1_min_people:
            cands.append(
                {
                    "event_id": eid,
                    "category": cat,
                    "topic_key": tk,
                    "trigger_rule": "cross_people",
                    "core_people": people,
                }
            )

    # R2: single core person has >= r2_min_posts posts mapping to same topic_key
    # Note: evidence_posts is CSV - instr() can't use indexes; acceptable for now
    rows_r2 = conn.execute(
        """
        SELECT category, topic_key, author_handle, COUNT(*) as n
        FROM posts p
        JOIN events e ON instr(e.evidence_posts, p.id) > 0
        WHERE p.posted_at >= ? AND p.author_handle IN (
            SELECT handle FROM people WHERE active=1 AND weight >= ?
        )
        GROUP BY e.category, e.topic_key, p.author_handle
        HAVING n >= ?
        """,
        (window_start, r1_min_weight, r2_min_posts),
    ).fetchall()
    for cat, tk, handle, _n in rows_r2:
        ev_row = conn.execute(
            "SELECT id, core_people FROM events WHERE category=? AND topic_key=?",
            (cat, tk),
        ).fetchone()
        if ev_row:
            cands.append(
                {
                    "event_id": ev_row[0],
                    "category": cat,
                    "topic_key": tk,
                    "trigger_rule": "burst",
                    "core_people": [h for h in (ev_row[1] or "").split(",") if h]
                    or [handle],
                }
            )

    # R3: evidence posts with >= r3_likes_threshold likes
    for eid, cat, tk, people_csv, posts_csv in rows:
        post_ids = [p for p in (posts_csv or "").split(",") if p]
        if not post_ids:
            continue
        placeholders = ",".join(["?"] * len(post_ids))
        rows_p = conn.execute(
            f"SELECT id, metrics_json FROM posts WHERE id IN ({placeholders})",
            post_ids,
        ).fetchall()
        for _pid, metrics_json in rows_p:
            m = json.loads(metrics_json or "{}")
            if (
                m.get("likes", 0) >= r3_likes_threshold
                and m.get("replies", 0) >= r3_core_replies
            ):
                cands.append(
                    {
                        "event_id": eid,
                        "category": cat,
                        "topic_key": tk,
                        "trigger_rule": "viral",
                        "core_people": [h for h in (people_csv or "").split(",") if h],
                    }
                )
                break

    seen: set[int] = set()
    uniq: list[dict] = []
    for c in cands:
        if c["event_id"] in seen:
            continue
        seen.add(c["event_id"])
        uniq.append(c)
    return uniq


def promote_to_redalert(
    conn: sqlite3.Connection, *, event_id: int, rule: str, core_people: list[str]
) -> None:
    now = int(time.time())
    conn.execute(
        "UPDATE events SET status='redalert', updated_at=? WHERE id=?", (now, event_id)
    )
    conn.execute(
        """
        INSERT INTO redalerts (event_id, triggered_at, trigger_rule, core_people)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(event_id) DO UPDATE SET
          triggered_at=excluded.triggered_at,
          trigger_rule=excluded.trigger_rule,
          core_people=excluded.core_people
        """,
        (event_id, now, rule, ",".join(core_people)),
    )


def run_detect(conn: sqlite3.Connection, rt, notify) -> int:
    cands = find_redalert_candidates(
        conn,
        window_hours=rt.redalert.r1_window_hours,
        r1_min_people=rt.redalert.r1_min_people,
        r1_min_weight=rt.redalert.r1_min_weight,
        r2_min_posts=rt.redalert.r2_min_posts,
        r3_likes_threshold=rt.redalert.r3_likes_threshold,
        r3_core_replies=rt.redalert.r3_core_replies,
    )
    n = 0
    for c in cands:
        row = conn.execute(
            "SELECT status FROM events WHERE id=?", (c["event_id"],)
        ).fetchone()
        if row and row[0] == "redalert":
            continue
        promote_to_redalert(
            conn,
            event_id=c["event_id"],
            rule=c["trigger_rule"],
            core_people=c["core_people"],
        )
        notify(c)
        n += 1
    return n
