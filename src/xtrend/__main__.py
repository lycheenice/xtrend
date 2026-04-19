from __future__ import annotations

import time
from pathlib import Path

import typer

from xtrend.adapters import x_source
from xtrend.cli.harvest import run_harvest
from xtrend.core import db
from xtrend.core.config import load_config

app = typer.Typer(help="xtrend — track AI trends on X")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG = REPO_ROOT / "config"
DEFAULT_DATA = REPO_ROOT / "data"


def _ctx():
    cfg = load_config(DEFAULT_CONFIG)
    conn = db.connect(DEFAULT_DATA / "xtrend.db")
    db.init_schema(conn)
    if not db.list_active_people(conn):
        db.seed_people(conn, cfg.people)
    return cfg, conn


@app.command()
def harvest(
    since_hours: int = typer.Option(6, help="fetch posts newer than N hours"),
):
    """Harvest X timelines + search into SQLite + raw jsonl."""
    cfg, conn = _ctx()
    source = x_source.build_source(cfg.sources)
    since = int(time.time()) - since_hours * 3600
    n = run_harvest(
        conn,
        source,
        since=since,
        raw_dir=DEFAULT_DATA / "raw",
        max_per_person=cfg.runtime.harvest.max_posts_per_person,
    )
    typer.echo(f"harvested {n} new posts")


@app.command()
def classify(limit: int = typer.Option(50)):
    """Classify new posts into events."""
    cfg, conn = _ctx()
    from xtrend.adapters.llm import build_llm
    from xtrend.cli.classify import run_classify

    llm = build_llm(cfg, conn)
    n = run_classify(conn, llm, limit=limit)
    typer.echo(f"classified {n} new events")


@app.command()
def init_db():
    """Initialize database + seed people from config."""
    _ctx()
    typer.echo("db initialized")


@app.command()
def detect():
    """Detect red-alerts and notify."""
    cfg, conn = _ctx()
    from xtrend.adapters.feishu import build_feishu
    from xtrend.cli.detect import run_detect

    feishu = build_feishu(cfg)

    def notify(cand: dict):
        feishu.send(
            cfg.sources.feishu.channels["redalert"],
            f"🚨 RED ALERT [{cand['category']}] {cand['topic_key']} "
            f"(rule={cand['trigger_rule']}, people={','.join(cand['core_people'])})",
        )

    n = run_detect(conn, cfg.runtime, notify)
    typer.echo(f"promoted {n} red-alerts")


@app.command()
def tick(since_hours: int = typer.Option(6, help="fetch posts newer than N hours")):
    """Run full pipeline: harvest → classify → detect → research → publish."""
    cfg, conn = _ctx()
    from xtrend.adapters import miraclefarms as mf_mod, x_source
    from xtrend.adapters.feishu import build_feishu
    from xtrend.adapters.llm import build_llm
    from xtrend.cli.tick import run_tick

    source = x_source.build_source(cfg.sources)
    llm = build_llm(cfg, conn)
    feishu = build_feishu(cfg)
    sink = mf_mod.build_sink(cfg)
    since = int(time.time()) - since_hours * 3600
    run_tick(
        conn,
        source,
        llm,
        feishu,
        sink,
        cfg.runtime,
        data_dir=DEFAULT_DATA,
        since=since,
        channels=cfg.sources.feishu.channels,
    )


@app.command("daily-brief")
def daily_brief():
    """Send daily digest to feishu."""
    cfg, conn = _ctx()
    from xtrend.adapters.feishu import build_feishu
    from xtrend.cli.daily import run_daily

    feishu = build_feishu(cfg)
    run_daily(conn, feishu, cfg.runtime, cfg.sources.feishu.channels)
    typer.echo("daily brief sent")


@app.command("drain-tasks")
def drain_tasks(limit: int = typer.Option(20)):
    """Drain pending tasks from the task queue."""
    cfg, conn = _ctx()
    from xtrend.adapters.feishu import build_feishu
    from xtrend.cli.drain import run_drain

    feishu = build_feishu(cfg)
    n = run_drain(conn, feishu, cfg, limit=limit)
    typer.echo(f"drained {n} tasks")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 3721):
    """Run the FastAPI webhook server."""
    from xtrend.server.webhook import run_server

    run_server(host=host, port=port)


if __name__ == "__main__":
    app()
