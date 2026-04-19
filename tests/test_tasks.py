import pytest
from xtrend.core import db, tasks
from xtrend.core.models import Task


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    yield c
    c.close()


def test_enqueue_and_pop(conn):
    tid = tasks.enqueue(conn, Task(kind="ad_hoc", payload={"q": "deepseek"}))
    popped = tasks.pop_pending(conn, limit=10)
    assert len(popped) == 1
    assert popped[0].id == tid
    assert popped[0].status == "running"


def test_pop_skips_running_tasks(conn):
    tasks.enqueue(conn, Task(kind="ad_hoc", payload={}))
    tasks.pop_pending(conn, limit=10)
    popped2 = tasks.pop_pending(conn, limit=10)
    assert len(popped2) == 0


def test_mark_done(conn):
    tid = tasks.enqueue(conn, Task(kind="ad_hoc", payload={}))
    tasks.pop_pending(conn, limit=10)
    tasks.mark_done(conn, tid, result={"answer": "ok"})
    row = conn.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()
    assert row[0] == "done"


def test_mark_failed(conn):
    tid = tasks.enqueue(conn, Task(kind="ad_hoc", payload={}))
    tasks.pop_pending(conn, limit=10)
    tasks.mark_failed(conn, tid, error="boom")
    row = conn.execute("SELECT status, error FROM tasks WHERE id=?", (tid,)).fetchone()
    assert row == ("failed", "boom")


def test_handle_add_person(conn):
    from xtrend.cli.drain import handle_intent

    handle_intent(
        conn,
        "add_person",
        {"handle": "dan_abramov", "category": "agent"},
        source="feishu:user_a",
    )
    people = db.list_active_people(conn)
    assert any(p.handle == "dan_abramov" for p in people)
