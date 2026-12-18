"""Transparent rule-based fit scorer with human-readable explanations."""

from __future__ import annotations

import re

from job_radar.domain.models import NormalizedVacancy, ScoringProfile


def _contains_keyword(haystack: str, keyword: str) -> bool:
    """Use token boundaries so short keywords like 'ai' do not match 'Ukraine' or 'Trainee'."""
    pattern = rf"(?<![a-z0-9]){re.escape(keyword.lower())}(?![a-z0-9])"
    return re.search(pattern, haystack) is not None


def score_vacancy(
    vacancy: NormalizedVacancy,
    profile: ScoringProfile,
) -> tuple[int, list[str], bool]:
    """Return (score 0..100, explanation list, is_blocked)."""
    haystack = " ".join(
        [vacancy.title, vacancy.company, vacancy.description, " ".join(vacancy.tags)]
    ).lower()
    reasons: list[str] = []

    for blocked in profile.blocked_keywords:
        if _contains_keyword(haystack, blocked):
            return 0, [f"Blocked keyword: '{blocked}'"], True

    score = 25
    if vacancy.is_remote:
        score += 20
        reasons.append("+20 remote role")
    elif profile.require_remote:
        score -= 30
        reasons.append("-30 not remote")

    matched_tech = [kw for kw in profile.target_keywords if _contains_keyword(haystack, kw)]
    if matched_tech:
        tech_points = min(35, len(matched_tech) * 7)
        score += tech_points
        reasons.append(f"+{tech_points} stack match ({', '.join(matched_tech[:5])})")

    title_lower = vacancy.title.lower()
    if any(_contains_keyword(title_lower, word) for word in profile.seniority_positive):
        score += 15
        reasons.append("+15 junior/entry level")
    if any(
        _contains_keyword(title_lower, word) or _contains_keyword(haystack, word)
        for word in profile.seniority_negative
    ):
        score -= 25
        reasons.append("-25 senior/high-experience requirement")

    if vacancy.salary_max is not None and vacancy.currency == "USD":
        if profile.min_salary_usd and vacancy.salary_max < profile.min_salary_usd:
            score -= 10
            reasons.append(f"-10 salary below ${profile.min_salary_usd}")
        else:
            score += 5
            reasons.append(f"+5 salary disclosed ({vacancy.salary_min}-{vacancy.salary_max} USD)")

    return max(0, min(100, score)), reasons, False
