from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field

Category = Literal["infra", "agent", "foundation", "app", "research"]
EventStatus = Literal["open", "redalert", "researching", "packaged", "archived"]
TaskStatus = Literal["pending", "running", "done", "failed"]
TaskKind = Literal[
    "harvest",
    "classify",
    "detect",
    "research",
    "package",
    "daily_brief",
    "ad_hoc",
    "config_update",
    "skill_update",
]


class Post(BaseModel):
    id: str
    author_handle: str
    author_name: str | None = None
    text: str
    url: str
    posted_at: int
    fetched_at: int
    lang: str | None = None
    media: dict = Field(default_factory=dict)
    metrics: dict = Field(default_factory=dict)
    raw: dict = Field(default_factory=dict)


class Person(BaseModel):
    handle: str
    display_name: str | None = None
    category: Category
    weight: int = 1
    active: bool = True
    added_at: int | None = None
    added_by: str = "seed"


class Event(BaseModel):
    id: int | None = None
    category: Category
    topic_key: str
    summary: str | None = None
    signal_score: float = 0.0
    core_people: list[str] = Field(default_factory=list)
    evidence_post_ids: list[str] = Field(default_factory=list)
    refs: list[dict] = Field(default_factory=list)
    status: EventStatus = "open"
    created_at: int | None = None
    updated_at: int | None = None


class RedAlert(BaseModel):
    event_id: int
    triggered_at: int
    trigger_rule: Literal["cross_people", "burst", "viral"]
    core_people: list[str]
    notified_at: int | None = None
    research_task_id: int | None = None


class Task(BaseModel):
    id: int | None = None
    kind: TaskKind
    payload: dict = Field(default_factory=dict)
    status: TaskStatus = "pending"
    source: str = "cron"
    created_at: int | None = None
    started_at: int | None = None
    finished_at: int | None = None
    error: str | None = None
    result: dict = Field(default_factory=dict)


class BriefPackage(BaseModel):
    slug: str
    category: Category
    title: str
    summary: str
    key_judgements: list[str]
    references: list[dict]
    evidence_post_ids: list[str]
    intro: str | None = None
