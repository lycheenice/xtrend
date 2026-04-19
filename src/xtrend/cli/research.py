from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from xtrend.core.models import BriefPackage

VALID_CATEGORIES = {"infra", "agent", "foundation", "app", "research"}
_URL_RE = re.compile(r"https?://\S+")

_RESEARCH_SYSTEM = """You are the research skill. Given a red-alert event with evidence posts and URLs:
1. Read the evidence posts and extracted URLs (arxiv / github / blog / youtube)
2. For up to N URLs, fetch the page content
3. Synthesize: what's the topic, why it matters, what 2-4 key judgements to surface, what references to cite

Output format (strict JSON only, no prose):
{
  "slug": "2026-04-19-short-kebab-slug",
  "category": "infra"|"agent"|"foundation"|"app"|"research",
  "title": "A concise Chinese title",
  "summary": "One-sentence (<100 chars) Chinese summary",
  "key_judgements": ["judgement 1", "judgement 2", ...],
  "references": [{"url": "...", "label": "..."}],
  "evidence_post_ids": ["id1", "id2"],
  "intro": "A 1-2 sentence Chinese intro matching miraclefarms intro format"
}"""


def _build_research_prompt(payload: dict, max_fetches: int) -> str:
    event = payload["event"]
    posts = payload.get("posts", [])
    urls = payload.get("external_urls", [])[:max_fetches]

    posts_text = "\n".join(
        f"- @{p['author_handle']}: {p['text']} ({p['url']})"
        for p in posts
    )
    urls_text = "\n".join(f"- {u}" for u in urls)

    return f"""Event: {event['category']} / {event['topic_key']}
Summary: {event.get('summary', 'N/A')}
Core people: {', '.join(event.get('core_people', []))}

Evidence posts:
{posts_text}

External URLs (fetch content for top {len(urls)}):
{urls_text}

Produce the BriefPackage JSON."""


def invoke_skill_llm(
    skill_name: str,
    input_payload: dict,
    workdir: Path,
    llm,
    timeout_sec: int,
    max_external_fetches: int = 6,
) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    in_path = workdir / "skill-input.json"
    out_path = workdir / "skill-output.json"
    in_path.write_text(json.dumps(input_payload, ensure_ascii=False), encoding="utf-8")

    prompt = _build_research_prompt(input_payload, max_external_fetches)
    resp = llm.chat(
        system=_RESEARCH_SYSTEM,
        user=prompt,
        model_hint="smart",
        max_tokens=4096,
    )

    try:
        result = json.loads(resp.text)
    except json.JSONDecodeError:
        raise RuntimeError(f"{skill_name} returned non-JSON: {resp.text[:500]}")

    out_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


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


def run_research(
    conn: sqlite3.Connection,
    event_id: int,
    data_dir: Path,
    llm,
    *,
    max_external_fetches: int = 6,
    timeout_sec: int = 300,
) -> BriefPackage:
    payload = build_research_input(conn, event_id)
    workdir = data_dir / "briefs" / f"event-{event_id}"
    draft = invoke_skill_llm(
        "research",
        payload,
        workdir,
        llm,
        timeout_sec,
        max_external_fetches,
    )
    pkg = validate_brief_draft(draft)
    conn.execute("UPDATE events SET status='researching' WHERE id=?", (event_id,))
    return pkg
