from __future__ import annotations

import json
import sqlite3

from fastapi import FastAPI, HTTPException, Request

from xtrend.adapters.feishu import parse_intent
from xtrend.adapters.llm import LLM
from xtrend.core import tasks as task_mod
from xtrend.core.models import Task


_INTENT_KIND_MAP: dict[str, str] = {
    "config_update": "config_update",
    "skill_update": "skill_update",
}


def _intent_to_kind(intent_name: str) -> str:
    return _INTENT_KIND_MAP.get(intent_name, "ad_hoc")


def create_app(
    *,
    conn: sqlite3.Connection,
    llm: LLM,
    verify_token: str,
) -> FastAPI:
    app = FastAPI(title="xtrend webhook")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/feishu/webhook")
    async def feishu_webhook(req: Request):
        body = await req.json()

        if body.get("type") == "url_verification":
            if body.get("token") != verify_token:
                raise HTTPException(401, "bad token")
            return {"challenge": body.get("challenge")}

        header = body.get("header", {})
        if header.get("token", "") and header["token"] != verify_token:
            raise HTTPException(401, "bad token")

        event_type = header.get("event_type", "")
        if event_type != "im.message.receive_v1":
            return {"ok": True, "ignored": event_type}

        event = body.get("event", {})
        message = event.get("message", {})
        chat_id = message.get("chat_id", "")
        sender = event.get("sender", {}).get("sender_id", {}).get("user_id", "unknown")
        content_raw = message.get("content", "{}")
        try:
            content = json.loads(content_raw)
            text = content.get("text", "").strip()
        except json.JSONDecodeError:
            text = content_raw

        if not text:
            return {"ok": True, "empty": True}

        text = text.lstrip("@xtrend").strip()

        intent = parse_intent(llm, text)
        kind = _intent_to_kind(intent.intent)
        task_id = task_mod.enqueue(
            conn,
            Task(
                kind=kind,
                payload=intent.params or {"query": text},
                source=f"feishu:{chat_id}:{sender}",
            ),
        )
        return {"ok": True, "task_id": task_id, "intent": intent.intent}

    return app


def run_server(host: str = "127.0.0.1", port: int = 3721) -> None:
    import os
    from pathlib import Path

    import uvicorn

    from xtrend.adapters.llm import build_llm
    from xtrend.core import db
    from xtrend.core.config import load_config

    repo_root = Path(__file__).resolve().parent.parent.parent.parent
    cfg = load_config(repo_root / "config")
    conn = db.connect(repo_root / "data" / "xtrend.db")
    db.init_schema(conn)
    llm = build_llm(cfg, conn)
    verify_token = os.environ.get(
        cfg.sources.feishu.verification_token_env, "dev-token"
    )

    app = create_app(conn=conn, llm=llm, verify_token=verify_token)
    uvicorn.run(app, host=host, port=port)
