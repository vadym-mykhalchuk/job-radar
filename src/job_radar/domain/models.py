"""Pydantic v2 domain models for normalized vacancies, scoring rubrics, and pipeline runs."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class VacancyStatus(StrEnum):
    NEW = "new"
    SHORTLISTED = "shortlisted"
    APPLIED = "applied"
    SKIPPED = "skipped"


class RawVacancy(BaseModel):
    """Unnormalized listing as scraped from an HTML board or fixture page."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source: str
    title: str
    company: str
    url: str
    location_text: str = ""
    salary_text: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class NormalizedVacancy(BaseModel):
    """Canonical vacancy record persisted to SQLite and scored against a profile."""

    dedup_key: str
    canonical_url: str
    source: str
    alternate_sources: list[str] = Field(default_factory=list)
    title: str
    company: str
    is_remote: bool
    location_text: str
    salary_min: int | None = None
    salary_max: int | None = None
    currency: str | None = None
    description: str
    tags: list[str] = Field(default_factory=list)
    score: int = Field(default=0, ge=0, le=100)
    score_reasons: list[str] = Field(default_factory=list)
    status: VacancyStatus = VacancyStatus.NEW
    first_seen_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ScoringProfile(BaseModel):
    """Weighted criteria used to rank vacancies transparently."""

    target_keywords: list[str] = Field(
        default_factory=lambda: [
            "python",
            "playwright",
            "fastapi",
            "django",
            "typescript",
            "react",
            "next.js",
            "automation",
            "ai",
            "sql",
            "postgresql",
            "api",
        ]
    )
    seniority_positive: list[str] = Field(
        default_factory=lambda: ["junior", "trainee", "intern", "entry", "associate"]
    )
    seniority_negative: list[str] = Field(
        default_factory=lambda: ["senior", "lead", "principal", "staff", "architect", "5+ years"]
    )
    blocked_keywords: list[str] = Field(
        default_factory=lambda: ["gambling", "igaming", "casino", "cold calling", "betting"]
    )
    require_remote: bool = True
    min_salary_usd: int | None = None


class RunSummary(BaseModel):
    """Metrics recorded for every pipeline execution."""

    run_id: str
    started_at: datetime
    collected_raw: int
    unique_after_dedup: int
    newly_inserted: int
    updated_existing: int
    blocked_or_filtered: int
    source_errors: list[str] = Field(default_factory=list)
