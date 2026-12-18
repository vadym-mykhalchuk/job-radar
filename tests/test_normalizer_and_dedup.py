"""Unit tests for URL canonicalization, salary parsing, and cross-source deduplication."""

from job_radar.domain.models import RawVacancy
from job_radar.services.deduplicator import deduplicate_vacancies
from job_radar.services.normalizer import canonicalize_url, normalize_vacancy, parse_salary


def test_canonicalize_url_strips_tracking_params() -> None:
    url = "https://Jobs.Example.com/role/42/?utm_source=tg&ref=home&id=7#apply"
    assert canonicalize_url(url) == "https://jobs.example.com/role/42?id=7"


def test_parse_salary_supports_usd_and_uah_ranges() -> None:
    assert parse_salary("$900 - $1,300 USD") == (900, 1300, "USD")
    assert parse_salary("35 000 - 45 000 грн") == (35000, 45000, "UAH")
    assert parse_salary("competitive") == (None, None, None)


def test_deduplicator_merges_company_suffix_variants() -> None:
    a = normalize_vacancy(
        RawVacancy(
            source="alpha",
            title="Junior Python Engineer",
            company="Northwind Cloud LLC",
            url="https://alpha.example/1?utm_source=x",
            salary_text="$1,000 USD",
            location_text="Remote",
            description="Short desc",
            tags=["python"],
        )
    )
    b = normalize_vacancy(
        RawVacancy(
            source="beta",
            title="Junior Python Engineer",
            company="Northwind Cloud",
            url="https://beta.example/99",
            salary_text="",
            location_text="Remote",
            description="Longer detailed description with FastAPI and SQL",
            tags=["fastapi"],
        )
    )
    merged = deduplicate_vacancies([a, b])

    assert len(merged) == 1
    assert merged[0].alternate_sources == ["beta"]
    assert merged[0].salary_min == 1000
    assert merged[0].currency == "USD"
    assert merged[0].tags == ["fastapi", "python"]
    assert "FastAPI" in merged[0].description
