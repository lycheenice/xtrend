import pytest

from xtrend.core import db
from xtrend.core.models import Event, Post
from xtrend.cli.research import build_research_input, validate_brief_draft


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    yield c
    c.close()


def test_build_research_input_includes_posts(conn):
    db.upsert_post(
        conn,
        Post(
            id="1",
            author_handle="sama",
            text="check arxiv 2401.12345",
            url="https://x.com/sama/status/1",
            posted_at=100,
            fetched_at=200,
        ),
    )
    eid = db.insert_event(
        conn,
        Event(
            category="foundation",
            topic_key="rl paper",
            core_people=["sama"],
            evidence_post_ids=["1"],
        ),
    )
    payload = build_research_input(conn, eid)
    assert payload["event"]["topic_key"] == "rl paper"
    assert payload["posts"][0]["text"].startswith("check arxiv")


def test_validate_brief_draft_accepts_good():
    draft = {
        "slug": "good-slug",
        "category": "infra",
        "title": "T",
        "summary": "s",
        "key_judgements": ["a"],
        "references": [{"url": "https://a", "label": "b"}],
        "evidence_post_ids": ["1"],
    }
    pkg = validate_brief_draft(draft)
    assert pkg.slug == "good-slug"


def test_validate_brief_draft_rejects_bad_category():
    draft = {
        "slug": "x",
        "category": "bogus",
        "title": "t",
        "summary": "s",
        "key_judgements": [],
        "references": [],
        "evidence_post_ids": [],
    }
    with pytest.raises(ValueError):
        validate_brief_draft(draft)
