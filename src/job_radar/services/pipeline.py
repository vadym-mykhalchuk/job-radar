"""Orchestrates multi-source collection, normalization, dedup, scoring, and persistence."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from job_radar.domain.models import NormalizedVacancy, RawVacancy, RunSummary, ScoringProfile
from job_radar.repositories.vacancy_repo import VacancyRepository
from job_radar.services.deduplicator import deduplicate_vacancies
from job_radar.services.normalizer import normalize_vacancy
from job_radar.services.scorer import score_vacancy
from job_radar.sources.base import VacancySource

logger = logging.getLogger(__name__)


class RadarPipeline:
    """Runs one fault-isolated pass across all configured vacancy sources."""

    def __init__(
        self,
        repository: VacancyRepository,
        profile: ScoringProfile | None = None,
    ) -> None:
        self._repository = repository
        self._profile = profile or ScoringProfile()

    def run(self, sources: Sequence[VacancySource], *, min_score: int = 0) -> RunSummary:
        started_at = datetime.now(UTC)
        raw_items: list[RawVacancy] = []
        source_errors: list[str] = []

        # Isolate source failures so one broken board never aborts the whole daily run.
        for source in sources:
            try:
                fetched = source.fetch()
                raw_items.extend(fetched)
            except Exception as exc:
                msg = f"{source.name}: {type(exc).__name__}: {exc}"
                logger.warning("Source failed: %s", msg)
                source_errors.append(msg)

        normalized = [normalize_vacancy(item) for item in raw_items]
        unique = deduplicate_vacancies(normalized)

        inserted = 0
        updated = 0
        filtered = 0

        for vacancy in unique:
            score, reasons, is_blocked = score_vacancy(vacancy, self._profile)
            if is_blocked or score < min_score:
                filtered += 1
                continue
            scored: NormalizedVacancy = vacancy.model_copy(
                update={"score": score, "score_reasons": reasons}
            )
            if self._repository.upsert(scored):
                inserted += 1
            else:
                updated += 1

        summary = RunSummary(
            run_id=uuid4().hex[:10],
            started_at=started_at,
            collected_raw=len(raw_items),
            unique_after_dedup=len(unique),
            newly_inserted=inserted,
            updated_existing=updated,
            blocked_or_filtered=filtered,
            source_errors=source_errors,
        )
        self._repository.record_run(summary)
        return summary
