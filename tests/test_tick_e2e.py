from __future__ import annotations

import json

import pytest

from xtrend.adapters.feishu import MockFeishu
from xtrend.adapters.llm import MockLLM
from xtrend.adapters.miraclefarms import FileBriefSink
from xtrend.adapters.x_source import MockXSource
from xtrend.cli.tick import run_tick
from xtrend.core import db
from xtrend.core.config import RuntimeCfg
from xtrend.core.models import Person


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    db.seed_people(
        c,
        [
            Person(handle="sama", category="foundation", weight=3),
            Person(handle="karpathy", category="foundation", weight=3),
        ],
    )
    yield c
    c.close()


def test_tick_harvest_to_classify(conn, tmp_path, monkeypatch):
    src = MockXSource(
        posts=[
            {
                "id": "100",
                "author_handle": "sama",
                "text": "new training method is incredible",
                "url": "u",
                "posted_at": 2_000_000,
                "fetched_at": 2_000_100,
                "metrics": {"likes": 5000, "replies": 30},
                "media": {},
                "raw": {},
            },
            {
                "id": "101",
                "author_handle": "karpathy",
                "text": "this training method looks promising",
                "url": "u",
                "posted_at": 2_000_200,
                "fetched_at": 2_000_300,
                "metrics": {"likes": 4000, "replies": 20},
                "media": {},
                "raw": {},
            },
        ]
    )

    classify_out = json.dumps(
        {
            "classified": [
                {
                    "post_id": "100",
                    "category": "foundation",
                    "topic_key": "new training method",
                    "tags": [],
                },
                {
                    "post_id": "101",
                    "category": "foundation",
                    "topic_key": "new training method",
                    "tags": [],
                },
            ]
        }
    )
    llm = MockLLM(responses={"cheap": classify_out, "smart": classify_out})
    feishu = MockFeishu()
    sink = FileBriefSink(repo_path=tmp_path / "mf", inbox_subdir="inbox")
    rt = RuntimeCfg()

    from xtrend.cli import package as pmod, research as rmod

    def fake_research_llm(skill_name, payload, workdir, llm, timeout_sec, max_external_fetches):
        return {
            "slug": "2026-04-19-new-training-method",
            "category": "foundation",
            "title": "新训练方法",
            "summary": "sama 和 karpathy 同时关注",
            "key_judgements": ["值得追踪"],
            "references": [{"url": "u", "label": "sama"}],
            "evidence_post_ids": ["100", "101"],
        }

    def fake_package(pkg_draft, data_dir, llm, timeout_sec=120):
        return pkg_draft

    monkeypatch.setattr(rmod, "invoke_skill_llm", fake_research_llm)
    monkeypatch.setattr(pmod, "run_package", fake_package)

    run_tick(
        conn,
        src,
        llm,
        feishu,
        sink,
        rt,
        data_dir=tmp_path,
        since=0,
        channels={
            "daily": "oc_daily_placeholder",
            "redalert": "oc_redalert_placeholder",
            "ops": "oc_ops_placeholder",
        },
    )

    n_posts = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    assert n_posts == 2
    n_events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert n_events == 1
    row = conn.execute("SELECT status FROM events").fetchone()
    assert row[0] in ("redalert", "researching", "packaged")
    assert any("RED ALERT" in t for (_, t, _) in feishu.sent)
