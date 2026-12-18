"""Offline fixture source reading local synthetic HTML boards."""

from __future__ import annotations

from pathlib import Path

from job_radar.domain.models import RawVacancy
from job_radar.sources.html_parser import parse_job_cards


class FixtureHtmlSource:
    """Reads a saved HTML snapshot so demos and CI stay deterministic and offline."""

    def __init__(self, html_path: Path, *, name: str, base_url: str) -> None:
        self._html_path = html_path
        self.name = name
        self._base_url = base_url

    def fetch(self) -> list[RawVacancy]:
        html = self._html_path.read_text(encoding="utf-8")
        return parse_job_cards(html, source_name=self.name, base_url=self._base_url)
