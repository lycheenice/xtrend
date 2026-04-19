from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from xtrend.core.models import BriefPackage


@dataclass
class SubmitResult:
    success: bool
    path: str
    error: str | None = None


class MiraclefarmsSink(Protocol):
    def submit_brief_package(self, pkg: BriefPackage) -> SubmitResult: ...


@dataclass
class FileBriefSink:
    repo_path: str | Path
    inbox_subdir: str = "briefs_inbox"

    def submit_brief_package(self, pkg: BriefPackage) -> SubmitResult:
        inbox = Path(self.repo_path) / self.inbox_subdir
        inbox.mkdir(parents=True, exist_ok=True)
        target = inbox / f"{pkg.slug}.json"
        try:
            target.write_text(pkg.model_dump_json(indent=2), encoding="utf-8")
            return SubmitResult(success=True, path=str(target))
        except OSError as e:
            return SubmitResult(success=False, path=str(target), error=str(e))


def build_sink(cfg) -> MiraclefarmsSink:
    return FileBriefSink(
        repo_path=cfg.sources.miraclefarms.repo_path,
        inbox_subdir=cfg.sources.miraclefarms.inbox_subdir,
    )
