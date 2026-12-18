"""Integration tests for RadarPipeline, SQLite status preservation, and CLI exports."""

from pathlib import Path

from openpyxl import load_workbook

from job_radar.cli import main
from job_radar.domain.models import RawVacancy, VacancyStatus
from job_radar.repositories.vacancy_repo import VacancyRepository
from job_radar.services.pipeline import RadarPipeline

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


class _BrokenSource:
    name = "broken"

    def fetch(self) -> list[RawVacancy]:
        raise ConnectionError("board temporarily unavailable")


def test_pipeline_isolates_source_errors_and_preserves_manual_status(tmp_path: Path) -> None:
    db_path = tmp_path / "radar.sqlite"
    out_dir = tmp_path / "out"

    exit_code = main(
        ["--db", str(db_path), "run", "--source", "fixtures", "--out", str(out_dir)]
    )
    assert exit_code == 0
    assert (out_dir / "vacancies.json").exists()
    assert (out_dir / "vacancies.csv").exists()
    assert (out_dir / "vacancies.xlsx").exists()
    assert (out_dir / "report.html").exists()

    wb = load_workbook(out_dir / "vacancies.xlsx")
    assert wb.sheetnames == ["Vacancies", "Run Summary"]

    repo = VacancyRepository(db_path)
    rows = repo.list_vacancies()
    # 7 raw cards -> 1 duplicate merged -> 1 blocked (iGaming) -> 5 stored
    assert len(rows) == 5

    top_key = rows[0].dedup_key
    assert repo.set_status(top_key, VacancyStatus.APPLIED) is True

    summary = RadarPipeline(repo).run([_BrokenSource()])
    assert len(summary.source_errors) == 1

    # Re-running the fixtures must keep APPLIED status untouched
    main(["--db", str(db_path), "run", "--source", "fixtures", "--out", str(out_dir)])
    refreshed = {r.dedup_key: r for r in repo.list_vacancies()}
    assert refreshed[top_key].status == VacancyStatus.APPLIED
