from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from typing import Literal, Protocol

import httpx

from xtrend.core import db
from xtrend.core.budget import BudgetExceeded
from xtrend.core.config import Config

ModelHint = Literal["smart", "cheap"]


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class LLM(Protocol):
    provider: str

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse: ...


@dataclass
class MockLLM:
    responses: dict[str, str]
    provider: str = "mock"

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse:
        text = self.responses.get(model_hint, "default")
        return LLMResponse(
            text=text, provider=self.provider, model=f"mock-{model_hint}"
        )


@dataclass
class BudgetDeniedLLM:
    provider: str

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse:
        raise BudgetExceeded(f"{self.provider}: denied")


@dataclass
class AnthropicLLM:
    api_key: str
    smart_model: str
    cheap_model: str
    conn: sqlite3.Connection | None = None
    budget_cfg: object | None = None
    provider: str = "anthropic"

    _client: object | None = field(default=None, init=False)

    def _get(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(api_key=self.api_key)
        return self._client

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse:
        from xtrend.core import budget

        model = self.smart_model if model_hint == "smart" else self.cheap_model
        if self.conn is not None and self.budget_cfg is not None:
            est = 0.01
            budget.guard(self.conn, self.budget_cfg, category="llm", est_cost=est)
        resp = self._get().messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        in_t = resp.usage.input_tokens
        out_t = resp.usage.output_tokens
        if "sonnet" in model:
            cost = in_t * 3e-6 + out_t * 15e-6
        else:
            cost = in_t * 1e-6 + out_t * 5e-6
        if self.conn is not None:
            db.log_budget(
                self.conn,
                provider=self.provider,
                category="llm",
                units=in_t + out_t,
                cost_usd=cost,
            )
        return LLMResponse(
            text=text,
            provider=self.provider,
            model=model,
            input_tokens=in_t,
            output_tokens=out_t,
            cost_usd=cost,
        )


@dataclass
class OpenRouterLLM:
    api_key: str
    smart_model: str
    cheap_model: str
    conn: sqlite3.Connection | None = None
    budget_cfg: object | None = None
    provider: str = "openrouter"
    base_url: str = "https://openrouter.ai/api/v1"

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse:
        from xtrend.core import budget

        model = self.smart_model if model_hint == "smart" else self.cheap_model
        if self.conn is not None and self.budget_cfg is not None:
            budget.guard(self.conn, self.budget_cfg, category="llm", est_cost=0.005)
        r = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "max_tokens": max_tokens,
            },
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        in_t = usage.get("prompt_tokens", 0)
        out_t = usage.get("completion_tokens", 0)
        cost = in_t * 0.15e-6 + out_t * 0.6e-6
        if self.conn is not None:
            db.log_budget(
                self.conn,
                provider=self.provider,
                category="llm",
                units=in_t + out_t,
                cost_usd=cost,
            )
        return LLMResponse(
            text=text,
            provider=self.provider,
            model=model,
            input_tokens=in_t,
            output_tokens=out_t,
            cost_usd=cost,
        )


@dataclass
class LLMRouter:
    smart_chain: list[LLM]
    cheap_chain: list[LLM]
    provider: str = "router"

    def chat(
        self, *, system: str, user: str, model_hint: ModelHint, max_tokens: int = 2048
    ) -> LLMResponse:
        chain = self.smart_chain if model_hint == "smart" else self.cheap_chain
        last_err: Exception | None = None
        for impl in chain:
            try:
                return impl.chat(
                    system=system,
                    user=user,
                    model_hint=model_hint,
                    max_tokens=max_tokens,
                )
            except BudgetExceeded as e:
                last_err = e
                continue
            except Exception as e:
                last_err = e
                continue
        raise BudgetExceeded(f"all providers failed: {last_err}") from last_err


def build_llm(cfg: Config, conn: sqlite3.Connection) -> LLM:
    bcfg = cfg.runtime.budget
    anth_key = os.environ.get(cfg.sources.llm.anthropic.api_key_env, "")
    or_key = os.environ.get(cfg.sources.llm.openrouter.api_key_env, "")
    anth = AnthropicLLM(
        api_key=anth_key,
        smart_model=cfg.sources.llm.anthropic.smart_model,
        cheap_model=cfg.sources.llm.anthropic.cheap_model,
        conn=conn,
        budget_cfg=bcfg,
    )
    openrouter = OpenRouterLLM(
        api_key=or_key,
        smart_model=cfg.sources.llm.openrouter.smart_model,
        cheap_model=cfg.sources.llm.openrouter.cheap_model,
        conn=conn,
        budget_cfg=bcfg,
    )
    smart_chain: list[LLM] = [anth, openrouter] if anth_key else [openrouter]
    cheap_chain: list[LLM] = [openrouter, anth] if or_key else [anth]
    return LLMRouter(smart_chain=smart_chain, cheap_chain=cheap_chain)
