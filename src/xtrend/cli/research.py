from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path

from xtrend.core.models import BriefPackage

VALID_CATEGORIES = {"infra", "agent", "foundation", "app", "research"}
_URL_RE = re.compile(r"https?://\S+")


def build_research_input(conn: sqlite3.Connection, event_id: int) -> dict:
    row = conn.execute(
        "SELECT id, category, topic_key, summary, core_people, evidence_posts "
        "FROM events WHERE id=?",
        (event_id,),
    ).fetchone()
    if not row:
        raise ValueError(f"event {event_id} not found")
    eid, cat, tk, summary, people_csv, posts_csv = row
    post_ids = [p for p in (posts_csv or "").split(",") if p]
    posts_data = []
    urls: set[str] = set()
    if post_ids:
        ph = ",".join(["?"] * len(post_ids))
        rows = conn.execute(
            f"SELECT id, author_handle, text, url FROM posts WHERE id IN ({ph})",
            post_ids,
        ).fetchall()
        for pid, handle, text, url in rows:
            posts_data.append(
                {"id": pid, "author_handle": handle, "text": text, "url": url}
            )
            urls.update(_URL_RE.findall(text))
    return {
        "event": {
            "id": eid,
            "category": cat,
            "topic_key": tk,
            "summary": summary,
            "core_people": [h for h in (people_csv or "").split(",") if h],
        },
        "posts": posts_data,
        "external_urls": sorted(urls)[:10],
    }


def validate_brief_draft(draft: dict) -> BriefPackage:
    if draft.get("category") not in VALID_CATEGORIES:
        raise ValueError(f"invalid category: {draft.get('category')!r}")
    required = [
        "slug",
        "category",
        "title",
        "summary",
        "key_judgements",
        "references",
        "evidence_post_ids",
    ]
    for f in required:
        if f not in draft:
            raise ValueError(f"missing field: {f}")
    return BriefPackage(**draft)


def invoke_skill_subprocess(
    skill_name: str,
    input_payload: dict,
    workdir: Path,
    timeout_sec: int,
) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    in_path = workdir / "skill-input.json"
    out_path = workdir / "skill-output.json"
    in_path.write_text(json.dumps(input_payload, ensure_ascii=False), encoding="utf-8")
    if out_path.exists():
        out_path.unlink()

    prompt = (
        f"Invoke the `{skill_name}` skill. "
        f"INPUT_PATH={in_path} OUTPUT_PATH={out_path}. "
        f"Read the input, do the work described in the skill's SKILL.md, "
        f"and write the JSON result to OUTPUT_PATH. Do not print anything."
    )
    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    subprocess.run(
        ["claude", "-p", prompt],
        cwd=str(repo_root),
        timeout=timeout_sec,
        check=True,
    )
    if not out_path.exists():
        raise RuntimeError(f"skill {skill_name} produced no output at {out_path}")
    return json.loads(out_path.read_text(encoding="utf-8"))


def run_research(
    conn: sqlite3.Connection,
    event_id: int,
    data_dir: Path,
    timeout_sec: int = 300,
) -> BriefPackage:
    payload = build_research_input(conn, event_id)
    workdir = data_dir / "briefs" / f"event-{event_id}"
    draft = invoke_skill_subprocess("research", payload, workdir, timeout_sec)
    pkg = validate_brief_draft(draft)
    conn.execute("UPDATE events SET status='researching' WHERE id=?", (event_id,))
    return pkg
