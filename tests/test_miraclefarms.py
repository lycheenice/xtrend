from pathlib import Path

from xtrend.adapters.miraclefarms import FileBriefSink
from xtrend.core.models import BriefPackage


def test_file_sink_writes_json(tmp_path):
    sink = FileBriefSink(repo_path=tmp_path, inbox_subdir="briefs_inbox")
    pkg = BriefPackage(
        slug="2026-04-19-test",
        category="infra",
        title="Test brief",
        summary="Summary",
        key_judgements=["j1"],
        references=[{"url": "https://x.com/a/status/1", "label": "src"}],
        evidence_post_ids=["1"],
    )
    result = sink.submit_brief_package(pkg)
    assert result.success
    assert Path(result.path).exists()
    assert Path(result.path).name == "2026-04-19-test.json"
