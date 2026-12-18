"""Unit tests for transparent rule-based fit scoring."""

from job_radar.domain.models import RawVacancy, ScoringProfile
from job_radar.services.normalizer import normalize_vacancy
from job_radar.services.scorer import score_vacancy


def test_blocks_excluded_industries() -> None:
    v = normalize_vacancy(
        RawVacancy(
            source="alpha",
            title="Junior Python Developer",
            company="SpinCo",
            url="https://alpha.example/1",
            location_text="Remote",
            description="Online casino analytics",
        )
    )
    score, reasons, blocked = score_vacancy(v, ScoringProfile())
    assert blocked is True
    assert score == 0
    assert any("casino" in r for r in reasons)


def test_rewards_remote_junior_matching_stack_over_onsite_senior() -> None:
    profile = ScoringProfile()
    good = normalize_vacancy(
        RawVacancy(
            source="alpha",
            title="Junior Python Automation Engineer",
            company="GoodCo",
            url="https://alpha.example/good",
            location_text="Remote",
            salary_text="$1,000 USD",
            description="FastAPI, Playwright, PostgreSQL",
        )
    )
    bad = normalize_vacancy(
        RawVacancy(
            source="alpha",
            title="Senior Architect",
            company="BadCo",
            url="https://alpha.example/bad",
            location_text="Office only",
            description="5+ years required",
        )
    )
    good_score, _, good_blocked = score_vacancy(good, profile)
    bad_score, _, bad_blocked = score_vacancy(bad, profile)

    assert not good_blocked and not bad_blocked
    assert good_score >= 80
    assert bad_score < 20


def test_short_keywords_use_word_boundaries() -> None:
    profile = ScoringProfile(target_keywords=["ai"])
    vacancy = normalize_vacancy(
        RawVacancy(
            source="alpha",
            title="Trainee QA Engineer",
            company="Ukraine Corp",
            url="https://alpha.example/qa",
            location_text="Remote",
            description="Maintain automated regression suites.",
        )
    )
    score, reasons, blocked = score_vacancy(vacancy, profile)
    assert not blocked
    assert not any("stack match" in r for r in reasons)
    assert score < 70
