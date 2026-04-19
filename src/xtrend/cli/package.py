from __future__ import annotations

import json
from pathlib import Path

from xtrend.cli.research import validate_brief_draft
from xtrend.core.models import BriefPackage

_PACKAGER_SYSTEM = """You are the brief-packager skill. Validate and refine a BriefPackage draft.

Check all required fields are present and valid. If category, title, or references need correction, fix them.
Return the corrected JSON. If there are issues, include an "error" field explaining what's wrong."""


def run_package(
    pkg_draft: BriefPackage, data_dir: Path, llm, timeout_sec: int = 120
) -> BriefPackage:
    workdir = data_dir / "briefs" / pkg_draft.slug
    workdir.mkdir(parents=True, exist_ok=True)

    prompt = f"""Validate and refine this BriefPackage draft:

{json.dumps(pkg_draft.model_dump(), ensure_ascii=False, indent=2)}

Return the corrected JSON only."""

    resp = llm.chat(
        system=_PACKAGER_SYSTEM,
        user=prompt,
        model_hint="smart",
        max_tokens=2048,
    )

    try:
        result = json.loads(resp.text)
    except json.JSONDecodeError:
        raise ValueError(f"brief-packager returned non-JSON: {resp.text[:500]}")

    if "error" in result:
        raise ValueError(f"brief-packager rejected draft: {result['error']}")
    return validate_brief_draft(result)
