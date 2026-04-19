import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from xtrend.adapters.llm import MockLLM
from xtrend.core import db
from xtrend.server.webhook import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db.connect(tmp_path / "t.db")
    conn = sqlite3.connect(
        str(tmp_path / "t.db"), check_same_thread=False, isolation_level=None
    )
    conn.execute("PRAGMA journal_mode=WAL")
    db.init_schema(conn)
    llm = MockLLM(
        responses={
            "cheap": json.dumps(
                {
                    "intent": "add_person",
                    "params": {"handle": "dan_abramov", "category": "agent"},
                }
            )
        }
    )
    app = create_app(conn=conn, llm=llm, verify_token="testtoken")
    yield TestClient(app)
    conn.close()


def test_url_verification_challenge(client):
    r = client.post(
        "/feishu/webhook",
        json={"type": "url_verification", "challenge": "abc", "token": "testtoken"},
    )
    assert r.status_code == 200
    assert r.json()["challenge"] == "abc"


def test_message_event_enqueues_task(client, tmp_path):
    payload = {
        "schema": "2.0",
        "header": {"event_type": "im.message.receive_v1", "token": "testtoken"},
        "event": {
            "sender": {"sender_id": {"user_id": "u1"}},
            "message": {
                "chat_id": "oc_abc",
                "content": json.dumps({"text": "盯一下 @dan_abramov, agent 类"}),
            },
        },
    }
    r = client.post("/feishu/webhook", json=payload)
    assert r.status_code == 200


def test_rejects_bad_token(client):
    r = client.post(
        "/feishu/webhook",
        json={"type": "url_verification", "challenge": "x", "token": "wrong"},
    )
    assert r.status_code == 401
