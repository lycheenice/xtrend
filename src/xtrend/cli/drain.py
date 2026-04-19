from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from xtrend.core import db, tasks as task_mod
from xtrend.core.models import Person, Task


def handle_intent(
    conn: sqlite3.Connection,
    intent: str,
    params: dict,
    source: str,
) -> dict:
    if intent == "add_person":
        handle = params.get("handle")
        category = params.get("category")
        if not handle or category not in {
            "infra",
            "agent",
            "foundation",
            "app",
            "research",
        }:
            return {"ok": False, "error": "missing or invalid handle/category"}
        p = Person(
            handle=handle,
            category=category,
            weight=2,
            active=True,
            added_at=int(time.time()),
            added_by=source,
        )
        db.seed_people(conn, [p])
        return {"ok": True, "message": f"added @{handle} to {category}"}

    if intent == "add_watchword":
        import tempfile
        import yaml

        rt_path = (
            Path(__file__).resolve().parent.parent.parent.parent
            / "config"
            / "runtime.yaml"
        )
        with rt_path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        data.setdefault("hot_words", [])
        new_words = params.get("words", [])
        for w in new_words:
            if w not in data["hot_words"]:
                data["hot_words"].append(w)
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", dir=rt_path.parent, delete=False, encoding="utf-8"
        )
        try:
            yaml.safe_dump(data, tmp, allow_unicode=True)
            tmp.close()
            Path(tmp.name).replace(rt_path)
        finally:
            if Path(tmp.name).exists():
                Path(tmp.name).unlink()
        return {"ok": True, "message": f"added {len(new_words)} watchwords"}

    if intent == "adhoc_research":
        tid = task_mod.enqueue(
            conn,
            Task(
                kind="ad_hoc",
                payload={"query": params.get("query", "")},
                source=source,
            ),
        )
        return {"ok": True, "message": f"queued ad-hoc research task {tid}"}

    if intent == "status":
        n_posts = conn.execute(
            "SELECT COUNT(*) FROM posts WHERE posted_at >= ?",
            (int(time.time()) - 86400,),
        ).fetchone()[0]
        n_ra = conn.execute(
            "SELECT COUNT(*) FROM redalerts WHERE triggered_at >= ?",
            (int(time.time()) - 86400,),
        ).fetchone()[0]
        return {"ok": True, "message": f"24h: {n_posts} posts, {n_ra} red-alerts"}

    return {"ok": False, "error": f"unknown intent: {intent}"}


def run_drain(conn: sqlite3.Connection, feishu, cfg, limit: int = 20) -> int:
    pending = task_mod.pop_pending(conn, limit=limit)
    for t in pending:
        try:
            if t.kind in {"config_update", "skill_update"}:
                feishu.send(
                    cfg.sources.feishu.channels["ops"],
                    f"⚠️ self-evolve request: {t.payload}",
                )
                task_mod.mark_done(conn, t.id, result={"deferred": True})
                continue
            intent_result = handle_intent(
                conn, t.kind, t.payload, source=t.source or "cron"
            )
            task_mod.mark_done(conn, t.id, result=intent_result)
            feishu.send(
                cfg.sources.feishu.channels["ops"],
                f"task {t.id} [{t.kind}] → {intent_result.get('message', 'done')}",
            )
        except Exception as e:
            task_mod.mark_failed(conn, t.id, error=str(e))
            feishu.send(cfg.sources.feishu.channels["ops"], f"task {t.id} FAILED: {e}")
    return len(pending)
