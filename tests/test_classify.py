import json

import pytest

from xtrend.adapters.llm import MockLLM
from xtrend.cli.classify import run_classify
from xtrend.core import db
from xtrend.core.models import Post


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    yield c
    c.close()


def test_classify_creates_events(conn):
    p = Post(
        id="1",
        author_handle="karpathy",
        text="vllm h2o kv cache",
        url="u",
        posted_at=100,
        fetched_at=200,
    )
    db.upsert_post(conn, p)
    llm = MockLLM(
        responses={
            "cheap": json.dumps(
                {
                    "classified": [
                        {
                            "post_id": "1",
                            "category": "infra",
                            "topic_key": "vllm h2o kv cache",
                            "tags": ["vllm", "kv-cache"],
                        }
                    ]
                }
            )
        }
    )
    n = run_classify(conn, llm, limit=10)
    assert n == 1
    row = conn.execute("SELECT category, topic_key FROM events").fetchone()
    assert row == ("infra", "vllm h2o kv cache")


def test_classify_ignores_invalid_category(conn):
    p = Post(
        id="1", author_handle="x", text="blah", url="u", posted_at=100, fetched_at=200
    )
    db.upsert_post(conn, p)
    llm = MockLLM(
        responses={
            "cheap": json.dumps(
                {
                    "classified": [
                        {
                            "post_id": "1",
                            "category": "bogus",
                            "topic_key": "x",
                            "tags": [],
                        }
                    ]
                }
            )
        }
    )
    n = run_classify(conn, llm, limit=10)
    assert n == 0
