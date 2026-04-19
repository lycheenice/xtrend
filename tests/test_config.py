from pathlib import Path
from xtrend.core.config import load_config, Config

REPO = Path(__file__).parent.parent


def test_load_all_configs():
    cfg = load_config(REPO / "config")
    assert isinstance(cfg, Config)
    assert len(cfg.categories) == 5
    assert "foundation" in cfg.categories
    assert any(p.handle == "karpathy" for p in cfg.people)
    assert cfg.runtime.budget.monthly_limit_usd == 10.0
