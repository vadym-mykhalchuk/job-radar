"""Cross-source deduplication merging metadata from duplicate postings."""

from __future__ import annotations

from collections.abc import Iterable

from job_radar.domain.models import NormalizedVacancy


def deduplicate_vacancies(items: Iterable[NormalizedVacancy]) -> list[NormalizedVacancy]:
    """Collapse vacancies sharing either a canonical URL or a normalized (company, title) key."""
    by_key: dict[str, NormalizedVacancy] = {}
    url_to_key: dict[str, str] = {}

    for item in items:
        existing_key = url_to_key.get(item.canonical_url) or (
            item.dedup_key if item.dedup_key in by_key else None
        )
        if existing_key is None:
            by_key[item.dedup_key] = item
            url_to_key[item.canonical_url] = item.dedup_key
            continue

        current = by_key[existing_key]
        alt_sources = sorted(
            {
                *current.alternate_sources,
                *([] if item.source == current.source else [item.source]),
            }
        )
        merged_tags = sorted({*current.tags, *item.tags})
        by_key[existing_key] = current.model_copy(
            update={
                "alternate_sources": alt_sources,
                "tags": merged_tags,
                # Prefer the richer record when one board omits salary or full description.
                "salary_min": (
                    current.salary_min if current.salary_min is not None else item.salary_min
                ),
                "salary_max": (
                    current.salary_max if current.salary_max is not None else item.salary_max
                ),
                "currency": current.currency or item.currency,
                "description": (
                    item.description
                    if len(item.description) > len(current.description)
                    else current.description
                ),
                "is_remote": current.is_remote or item.is_remote,
            }
        )
        url_to_key[item.canonical_url] = existing_key

    return list(by_key.values())
