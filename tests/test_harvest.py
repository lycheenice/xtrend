import pytest
from xtrend.core import db
from xtrend.core.models import Person
from xtrend.cli.harvest import run_harvest
from xtrend.adapters.x_source import MockXSource


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    db.seed_people(c, [Person(handle="karpathy", category="foundation", weight=3)])
    yield c
    c.close()


def test_harvest_stores_posts(conn, tmp_path):
    src = MockXSource(
        posts=[
            {
                "id": "100",
                "author_handle": "karpathy",
                "text": "new RL result",
                "url": "https://x.com/karpathy/status/100",
                "posted_at": 2_000_000,
                "fetched_at": 2_000_100,
            }
        ]
    )
    n = run_harvest(conn, src, since=0, raw_dir=tmp_path / "raw", max_per_person=10)
    assert n == 1
    row = db.get_post(conn, "100")
    assert row is not None
    jsonl_files = list((tmp_path / "raw").glob("*.jsonl"))
    assert len(jsonl_files) == 1


def test_harvest_is_idempotent(conn, tmp_path):
    src = MockXSource(
        posts=[
            {
                "id": "100",
                "author_handle": "karpathy",
                "text": "x",
                "url": "u",
                "posted_at": 1,
                "fetched_at": 2,
            }
        ]
    )
    run_harvest(conn, src, since=0, raw_dir=tmp_path / "raw", max_per_person=10)
    run_harvest(conn, src, since=0, raw_dir=tmp_path / "raw", max_per_person=10)
    count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    assert count == 1
