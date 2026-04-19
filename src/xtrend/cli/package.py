from __future__ import annotations

from pathlib import Path

from xtrend.cli.research import invoke_skill_subprocess, validate_brief_draft
from xtrend.core.models import BriefPackage


def run_package(
    pkg_draft: BriefPackage, data_dir: Path, timeout_sec: int = 120
) -> BriefPackage:
    workdir = data_dir / "briefs" / pkg_draft.slug
    result = invoke_skill_subprocess(
        "brief-packager", pkg_draft.model_dump(), workdir, timeout_sec
    )
    if "error" in result:
        raise ValueError(f"brief-packager rejected draft: {result['error']}")
    return validate_brief_draft(result)
