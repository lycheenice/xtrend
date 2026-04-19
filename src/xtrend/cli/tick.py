from __future__ import annotations

import sqlite3
from pathlib import Path

from xtrend.cli.classify import run_classify
from xtrend.cli.detect import run_detect
from xtrend.cli.harvest import run_harvest
from xtrend.cli.package import run_package
from xtrend.cli.research import run_research
from xtrend.core.config import RuntimeCfg


def run_tick(
    conn: sqlite3.Connection,
    source,
    llm,
    feishu,
    sink,
    rt: RuntimeCfg,
    *,
    data_dir: Path,
    since: int,
    channels: dict,
) -> None:
    n_new = run_harvest(
        conn,
        source,
        since=since,
        raw_dir=data_dir / "raw",
        max_per_person=rt.harvest.max_posts_per_person,
    )
    print(f"[tick] harvested {n_new} new posts")

    n_events = run_classify(conn, llm, limit=200)
    print(f"[tick] classified {n_events} new events")

    def notify_redalert(cand: dict):
        feishu.send(
            channels["redalert"],
            f"🚨 RED ALERT [{cand['category']}] {cand['topic_key']} "
            f"(rule={cand['trigger_rule']}, "
            f"people={','.join(cand['core_people'])})",
        )

    n_alerts = run_detect(conn, rt, notify_redalert)
    print(f"[tick] promoted {n_alerts} red-alerts")

    new_alerts = conn.execute(
        "SELECT event_id FROM redalerts WHERE research_task_id IS NULL"
    ).fetchall()
    for (eid,) in new_alerts:
        conn.execute(
            "UPDATE redalerts SET research_task_id=? WHERE event_id=?",
            (1, eid),
        )
        try:
            pkg_draft = run_research(
                conn,
                eid,
                data_dir=data_dir,
                llm=llm,
                max_external_fetches=rt.research.max_external_fetches,
                timeout_sec=rt.research.subprocess_timeout_sec,
            )
            pkg_final = run_package(pkg_draft, data_dir=data_dir, llm=llm)
            result = sink.submit_brief_package(pkg_final)
            if result.success:
                conn.execute("UPDATE events SET status='packaged' WHERE id=?", (eid,))
                conn.execute(
                    "UPDATE redalerts SET research_task_id=0 WHERE event_id=?", (eid,)
                )
                feishu.send(
                    channels["redalert"],
                    f"📦 研究完成: {pkg_final.title}\n路径: {result.path}\n回复 /confirm-publish {pkg_final.slug} 发布",
                )
            else:
                conn.execute(
                    "UPDATE redalerts SET research_task_id=NULL WHERE event_id=?",
                    (eid,),
                )
                feishu.send(
                    channels["ops"], f"miraclefarms submit failed: {result.error}"
                )
        except Exception as e:
            conn.execute(
                "UPDATE redalerts SET research_task_id=NULL WHERE event_id=?",
                (eid,),
            )
            feishu.send(
                channels["ops"], f"research/package failed for event {eid}: {e}"
            )
