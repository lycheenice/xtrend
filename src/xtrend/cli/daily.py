from __future__ import annotations

import sqlite3
import time

from xtrend.core.config import RuntimeCfg


def build_daily_brief(conn: sqlite3.Connection, rt: RuntimeCfg) -> str:
    yesterday = int(time.time()) - 86400
    lines = ["# xtrend 日报", ""]
    cats = ["infra", "agent", "foundation", "app", "research"]
    for cat in cats:
        rows = conn.execute(
            "SELECT topic_key, core_people, status, updated_at FROM events "
            "WHERE category=? AND updated_at >= ? "
            "ORDER BY signal_score DESC, updated_at DESC LIMIT 5",
            (cat, yesterday),
        ).fetchall()
        if not rows:
            continue
        lines.append(f"## {cat.upper()}")
        for tk, people, status, _ in rows:
            marker = "🚨" if status == "redalert" else "•"
            lines.append(f"{marker} {tk} — {people}")
        lines.append("")
    return "\n".join(lines)


def run_daily(conn, feishu, rt, channels) -> None:
    text = build_daily_brief(conn, rt)
    feishu.send(channels["daily"], text)
