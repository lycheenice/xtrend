from __future__ import annotations
from pathlib import Path
from pydantic import BaseModel, Field
import yaml
from xtrend.core.models import Person


class CategoryDef(BaseModel):
    label: str
    keywords: list[str] = Field(default_factory=list)


class ApifyCfg(BaseModel):
    token_env: str
    actor: str
    max_tweets_per_run: int = 500


class NitterCfg(BaseModel):
    instances: list[str]
    timeout_sec: int = 15


class XCfg(BaseModel):
    primary: str
    apify: ApifyCfg
    nitter: NitterCfg


class AnthropicCfg(BaseModel):
    api_key_env: str
    smart_model: str
    cheap_model: str


class OpenRouterCfg(BaseModel):
    api_key_env: str
    cheap_model: str
    smart_model: str


class MiniMaxCfg(BaseModel):
    api_key_env: str
    cheap_model: str


class LLMCfg(BaseModel):
    smart_provider: str
    cheap_provider: str
    anthropic: AnthropicCfg
    openrouter: OpenRouterCfg
    minimax: MiniMaxCfg


class FeishuCfg(BaseModel):
    app_id_env: str
    app_secret_env: str
    verification_token_env: str
    channels: dict[str, str]


class MiraclefarmsCfg(BaseModel):
    repo_path: str
    inbox_subdir: str


class SourcesCfg(BaseModel):
    x: XCfg
    llm: LLMCfg
    feishu: FeishuCfg
    miraclefarms: MiraclefarmsCfg


class HarvestRuntime(BaseModel):
    interval_hours: int = 2
    timeline_since_hours: int = 6
    max_posts_per_person: int = 50


class RedAlertRuntime(BaseModel):
    r1_window_hours: int = 72
    r1_min_people: int = 2
    r1_min_weight: int = 2
    r2_min_posts: int = 3
    r3_likes_threshold: int = 10000
    r3_core_replies: int = 50


class ResearchRuntime(BaseModel):
    max_external_fetches: int = 6
    subprocess_timeout_sec: int = 300


class BudgetRuntime(BaseModel):
    monthly_limit_usd: float = 10.0
    warn_at_pct: int = 80
    stop_llm_at_pct: int = 100
    x_budget_usd: float = 5.0
    llm_budget_usd: float = 5.0


class RuntimeCfg(BaseModel):
    harvest: HarvestRuntime = Field(default_factory=HarvestRuntime)
    redalert: RedAlertRuntime = Field(default_factory=RedAlertRuntime)
    research: ResearchRuntime = Field(default_factory=ResearchRuntime)
    budget: BudgetRuntime = Field(default_factory=BudgetRuntime)
    hot_words: list[str] = Field(default_factory=list)


class Config(BaseModel):
    categories: dict[str, CategoryDef]
    people: list[Person]
    sources: SourcesCfg
    runtime: RuntimeCfg


def _load_yaml(path: Path) -> dict:
    with path.open() as f:
        return yaml.safe_load(f) or {}


def load_config(config_dir: Path | str) -> Config:
    d = Path(config_dir)
    cats_raw = _load_yaml(d / "categories.yaml").get("categories", {})
    people_raw = _load_yaml(d / "people.yaml").get("people", [])
    sources_raw = _load_yaml(d / "sources.yaml")
    runtime_raw = _load_yaml(d / "runtime.yaml")

    return Config(
        categories={k: CategoryDef(**v) for k, v in cats_raw.items()},
        people=[Person(**p) for p in people_raw],
        sources=SourcesCfg(**sources_raw),
        runtime=RuntimeCfg(**runtime_raw),
    )
