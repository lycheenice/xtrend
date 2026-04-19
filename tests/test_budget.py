import pytest
from xtrend.core import db, budget
from xtrend.core.budget import BudgetExceeded
from xtrend.core.config import BudgetRuntime


@pytest.fixture
def conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_schema(c)
    yield c
    c.close()


def test_guard_allows_under_limit(conn):
    cfg = BudgetRuntime(monthly_limit_usd=10.0, llm_budget_usd=5.0)
    db.log_budget(conn, provider="anthropic", category="llm", units=1000, cost_usd=1.0)
    budget.guard(conn, cfg, category="llm", est_cost=1.0)


def test_guard_blocks_over_limit(conn):
    cfg = BudgetRuntime(monthly_limit_usd=10.0, llm_budget_usd=5.0)
    db.log_budget(conn, provider="anthropic", category="llm", units=1, cost_usd=4.9)
    with pytest.raises(BudgetExceeded):
        budget.guard(conn, cfg, category="llm", est_cost=0.2)


def test_warn_triggered_at_80pct(conn):
    cfg = BudgetRuntime(monthly_limit_usd=10.0, llm_budget_usd=5.0, warn_at_pct=80)
    db.log_budget(conn, provider="anthropic", category="llm", units=1, cost_usd=4.0)
    status = budget.status(conn, cfg, category="llm")
    assert status.warning is True


def test_x_and_llm_budgets_independent(conn):
    cfg = BudgetRuntime(x_budget_usd=5.0, llm_budget_usd=5.0)
    db.log_budget(conn, provider="apify", category="x_data", units=100, cost_usd=4.9)
    budget.guard(conn, cfg, category="llm", est_cost=1.0)
