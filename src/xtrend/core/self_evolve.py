"""Audit log for AI-driven self-evolution.

Every auto-merged change must call `log_evolve()` with a short description
and the resulting commit hash. Human reviewers can read `logs/self-evolve.md`
to see what the system has changed about itself over time.
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path


def log_evolve(log_path: Path, *, what: str, why: str, commit: str) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"- `{ts}` — {what}\n  - why: {why}\n  - commit: `{commit}`\n"
    if not log_path.exists():
        log_path.write_text("# xtrend self-evolve audit\n\n", encoding="utf-8")
    with log_path.open("a", encoding="utf-8") as f:
        f.write(line)


def current_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except Exception:
        return "unknown"
