"""Smoke test: make sure the CLI loads without import errors."""

import subprocess
import sys


def test_cli_help_works():
    r = subprocess.run(
        [sys.executable, "-m", "xtrend", "--help"],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0
    assert "harvest" in r.stdout
    assert "tick" in r.stdout
    assert "daily-brief" in r.stdout


def test_all_modules_importable():  # noqa: C901
    import xtrend.adapters.feishu  # noqa: F401
    import xtrend.adapters.llm  # noqa: F401
    import xtrend.adapters.miraclefarms  # noqa: F401
    import xtrend.adapters.x_source  # noqa: F401
    import xtrend.cli.classify  # noqa: F401
    import xtrend.cli.daily  # noqa: F401
    import xtrend.cli.detect  # noqa: F401
    import xtrend.cli.drain  # noqa: F401
    import xtrend.cli.harvest  # noqa: F401
    import xtrend.cli.package  # noqa: F401
    import xtrend.cli.research  # noqa: F401
    import xtrend.cli.tick  # noqa: F401
    import xtrend.core.budget  # noqa: F401
    import xtrend.core.config  # noqa: F401
    import xtrend.core.db  # noqa: F401
    import xtrend.core.dedup  # noqa: F401
    import xtrend.core.models  # noqa: F401
    import xtrend.core.self_evolve  # noqa: F401
    import xtrend.core.tasks  # noqa: F401
    import xtrend.server.webhook  # noqa: F401
