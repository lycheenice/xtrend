from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from xtrend.core import db
from xtrend.core.config import BudgetRuntime


class BudgetExceeded(Exception):
    pass


@dataclass
class BudgetStatus:
    category: str
    spent_usd: float
    limit_usd: float
    pct: float
    warning: bool
    stopped: bool


def _limit_for(cfg: BudgetRuntime, category: str) -> float:
    if category == "x_data":
        return cfg.x_budget_usd
    if category == "llm":
        return cfg.llm_budget_usd
    return cfg.monthly_limit_usd


def status(
    conn: sqlite3.Connection, cfg: BudgetRuntime, *, category: str
) -> BudgetStatus:
    limit = _limit_for(cfg, category)
    spent = db.month_spend(conn, category=category)
    pct = (spent / limit * 100) if limit > 0 else 0.0
    return BudgetStatus(
        category=category,
        spent_usd=spent,
        limit_usd=limit,
        pct=pct,
        warning=pct >= cfg.warn_at_pct,
        stopped=pct >= cfg.stop_llm_at_pct,
    )


def guard(
    conn: sqlite3.Connection, cfg: BudgetRuntime, *, category: str, est_cost: float
) -> None:
    limit = _limit_for(cfg, category)
    spent = db.month_spend(conn, category=category)
    if spent + est_cost > limit:
        raise BudgetExceeded(
            f"{category} spend would exceed limit: "
            f"${spent:.2f} + ${est_cost:.2f} > ${limit:.2f}"
        )
