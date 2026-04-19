from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from xtrend.adapters.llm import LLM

IntentName = Literal[
    "add_person",
    "add_watchword",
    "adhoc_research",
    "status",
    "config_update",
    "skill_update",
    "unknown",
]

INTENT_SCHEMA_PROMPT = """You extract intents from a Feishu chat message addressed to xtrend, an AI trend-tracking bot.

Valid intents and their params:
- add_person: { handle: str, category: 'infra'|'agent'|'foundation'|'app'|'research' }
- add_watchword: { words: [str] }
- adhoc_research: { query: str }
- status: {}
- config_update: { path: str, value: any }
- skill_update: { skill: str, instruction: str }
- unknown: {}

Return STRICT JSON, one line: {"intent": "...", "params": {...}}
Do not include any prose. If unclear, return intent=unknown.
"""


@dataclass
class FeishuIntent:
    intent: IntentName
    params: dict


def parse_intent(llm: LLM, message: str) -> FeishuIntent:
    resp = llm.chat(
        system=INTENT_SCHEMA_PROMPT,
        user=f"Message: {message}",
        model_hint="cheap",
        max_tokens=256,
    )
    try:
        data = json.loads(resp.text.strip())
        return FeishuIntent(
            intent=data.get("intent", "unknown"), params=data.get("params", {})
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        return FeishuIntent(intent="unknown", params={})


class Feishu(Protocol):
    def send(self, channel: str, text: str, card: dict | None = None) -> None: ...


@dataclass
class FeishuClient:
    app_id: str
    app_secret: str
    _token: str | None = None
    _token_exp: int = 0

    def _access_token(self) -> str:
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        r = httpx.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        self._token = data["tenant_access_token"]
        self._token_exp = int(time.time()) + data.get("expire", 7200)
        return self._token

    def send(self, channel: str, text: str, card: dict | None = None) -> None:
        if channel.startswith("oc_") and "placeholder" in channel:
            print(f"[feishu:dev] to={channel} text={text[:120]}")
            return
        payload: dict
        if card is not None:
            payload = {
                "receive_id": channel,
                "msg_type": "interactive",
                "content": json.dumps(card),
            }
        else:
            payload = {
                "receive_id": channel,
                "msg_type": "text",
                "content": json.dumps({"text": text}),
            }
        r = httpx.post(
            "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
            headers={"Authorization": f"Bearer {self._access_token()}"},
            json=payload,
            timeout=15,
        )
        r.raise_for_status()


@dataclass
class MockFeishu:
    sent: list[tuple[str, str, dict | None]]

    def __init__(self) -> None:
        self.sent = []

    def send(self, channel: str, text: str, card: dict | None = None) -> None:
        self.sent.append((channel, text, card))


def build_feishu(cfg) -> Feishu:
    app_id = os.environ.get(cfg.sources.feishu.app_id_env, "")
    app_secret = os.environ.get(cfg.sources.feishu.app_secret_env, "")
    if not (app_id and app_secret):
        return MockFeishu()
    return FeishuClient(app_id=app_id, app_secret=app_secret)
