from __future__ import annotations

import time

import pytest

from xtrend.cli.detect import find_redalert_candidates, promote_to_redalert
from xtrend.core import db
from xtrend.core.models import Event, Person, Post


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


def _post(pid, handle, text, posted_at, likes=100):
    return Post(
        id=pid,
        author_handle=handle,
        text=text,
        url=f"https://x.com/{handle}/status/{pid}",
        posted_at=posted_at,
        fetched_at=posted_at,
        metrics={"likes": likes, "retweets": 10},
    )


def test_r1_cross_people_triggers(conn):
    now = int(time.time())
    db.upsert_post(conn, _post("1", "sama", "new RL paper exciting", now - 3600))
    db.upsert_post(conn, _post("2", "karpathy", "new RL paper", now - 1800))
    db.insert_event(
        conn,
        Event(
            category="foundation",
            topic_key="new rl paper",
            core_people=["sama", "karpathy"],
            evidence_post_ids=["1", "2"],
        ),
    )
    cands = find_redalert_candidates(
        conn,
        window_hours=72,
        r1_min_people=2,
        r1_min_weight=2,
        r2_min_posts=3,
        r3_likes_threshold=10000,
        r3_core_replies=50,
    )
    assert any(c["trigger_rule"] == "cross_people" for c in cands)


def test_r3_viral_triggers(conn):
    now = int(time.time())
    db.upsert_post(
        conn, _post("1", "sama", "launching something", now - 1800, likes=15000)
    )
    db.insert_event(
        conn,
        Event(
            category="foundation",
            topic_key="launching something",
            core_people=["sama"],
            evidence_post_ids=["1"],
        ),
    )
    cands = find_redalert_candidates(
        conn,
        window_hours=72,
        r1_min_people=2,
        r1_min_weight=2,
        r2_min_posts=3,
        r3_likes_threshold=10000,
        r3_core_replies=0,
    )
    assert any(c["trigger_rule"] == "viral" for c in cands)


def test_promote_marks_event_and_inserts_redalert(conn):
    db.insert_event(
        conn,
        Event(
            category="infra",
            topic_key="t",
            core_people=["sama"],
            evidence_post_ids=["1"],
        ),
    )
    eid = conn.execute("SELECT id FROM events").fetchone()[0]
    promote_to_redalert(
        conn, event_id=eid, rule="cross_people", core_people=["sama", "karpathy"]
    )
    row = conn.execute("SELECT status FROM events WHERE id=?", (eid,)).fetchone()
    assert row[0] == "redalert"
    ra = conn.execute(
        "SELECT trigger_rule FROM redalerts WHERE event_id=?", (eid,)
    ).fetchone()
    assert ra[0] == "cross_people"


def test_r2_single_person_focus_triggers(conn):
    now = int(time.time())
    for i in range(3):
        db.upsert_post(
            conn,
            _post(str(100 + i), "sama", f"rl breakthrough take {i}", now - 1000 * i),
        )
    db.insert_event(
        conn,
        Event(
            category="foundation",
            topic_key="rl breakthrough",
            core_people=["sama"],
            evidence_post_ids=["100", "101", "102"],
        ),
    )
    cands = find_redalert_candidates(
        conn,
        window_hours=72,
        r1_min_people=2,
        r1_min_weight=2,
        r2_min_posts=3,
        r3_likes_threshold=10000,
        r3_core_replies=50,
    )
    assert any(c["trigger_rule"] == "burst" for c in cands)
