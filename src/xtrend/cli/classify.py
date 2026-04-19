from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from xtrend.adapters.llm import LLM
from xtrend.core import db
from xtrend.core.models import Event, Post

VALID_CATEGORIES = {"infra", "agent", "foundation", "app", "research"}


def _prompt():
    sys.path.insert(
        0,
        str(
            Path(__file__).resolve().parent.parent.parent.parent
            / ".claude"
            / "skills"
            / "classify"
        ),
    )
    import prompt

    return prompt


def _select_unclassified_posts(conn: sqlite3.Connection, limit: int) -> list[Post]:
    rows = conn.execute(
        """
        SELECT p.id, p.author_handle, p.author_name, p.text, p.url,
               p.posted_at, p.fetched_at, p.lang, p.media_json, p.metrics_json, p.raw_json
        FROM posts p
        LEFT JOIN events e ON instr(e.evidence_posts, p.id) > 0
        WHERE e.id IS NULL
        ORDER BY p.posted_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [
        Post(
            id=r[0],
            author_handle=r[1],
            author_name=r[2],
            text=r[3],
            url=r[4],
            posted_at=r[5],
            fetched_at=r[6],
            lang=r[7],
            media=json.loads(r[8] or "{}"),
            metrics=json.loads(r[9] or "{}"),
            raw=json.loads(r[10] or "{}"),
        )
        for r in rows
    ]


def run_classify(conn: sqlite3.Connection, llm: LLM, *, limit: int = 50) -> int:
    posts = _select_unclassified_posts(conn, limit)
    if not posts:
        return 0
    prompt = _prompt()
    user = prompt.build_user_prompt([p.model_dump() for p in posts])
    resp = llm.chat(
        system=prompt.SYSTEM, user=user, model_hint="cheap", max_tokens=2048
    )
    try:
        data = json.loads(resp.text.strip())
    except json.JSONDecodeError:
        print(f"[classify] bad JSON from llm: {resp.text[:200]!r}")
        return 0

    by_id = {p.id: p for p in posts}
    groups: dict[tuple[str, str], list[str]] = {}
    for item in data.get("classified", []):
        pid = item.get("post_id")
        cat = item.get("category")
        tk = item.get("topic_key", "").strip()
        if pid not in by_id or cat not in VALID_CATEGORIES or not tk:
            continue
        groups.setdefault((cat, tk), []).append(pid)

    n_events = 0
    for (cat, tk), pids in groups.items():
        core_people = list(dict.fromkeys(by_id[pid].author_handle for pid in pids))
        e = Event(
            category=cat,
            topic_key=tk,
            summary=by_id[pids[0]].text[:180],
            core_people=core_people,
            evidence_post_ids=pids,
        )
        db.insert_event(conn, e)
        n_events += 1
    return n_events
