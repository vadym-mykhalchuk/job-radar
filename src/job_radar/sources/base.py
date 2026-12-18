"""Source protocol decoupling scraping adapters from normalization and storage."""

from __future__ import annotations

from typing import Protocol

from job_radar.domain.models import RawVacancy


class VacancySource(Protocol):
    """Any board reader returning raw listings."""

    name: str

    def fetch(self) -> list[RawVacancy]:
        ...
