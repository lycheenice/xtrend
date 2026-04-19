import pytest
from xtrend.core import db
from xtrend.core.models import Event, Person, Post


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    yield c
    c.close()


def test_schema_creates_all_tables(conn):
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    names = [r[0] for r in rows]
    assert "posts" in names
    assert "people" in names
    assert "events" in names
    assert "redalerts" in names
    assert "tasks" in names
    assert "budget_ledger" in names


def test_insert_and_get_post(conn):
    p = Post(
        id="1",
        author_handle="karpathy",
        text="hi",
        url="https://x.com/karpathy/status/1",
        posted_at=100,
        fetched_at=200,
    )
    db.upsert_post(conn, p)
    fetched = db.get_post(conn, "1")
    assert fetched is not None
    assert fetched.author_handle == "karpathy"


def test_upsert_post_is_idempotent(conn):
    p = Post(id="1", author_handle="a", text="hi", url="x", posted_at=1, fetched_at=2)
    db.upsert_post(conn, p)
    db.upsert_post(conn, p)
    count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    assert count == 1


def test_insert_event_returns_id(conn):
    e = Event(category="infra", topic_key="vllm-h2o")
    eid = db.insert_event(conn, e)
    assert isinstance(eid, int) and eid > 0


def test_seed_people(conn):
    people = [
        Person(handle="karpathy", category="foundation", weight=3),
        Person(handle="sama", category="foundation", weight=3),
    ]
    db.seed_people(conn, people)
    rows = conn.execute("SELECT COUNT(*) FROM people WHERE active=1").fetchone()
    assert rows[0] == 2
