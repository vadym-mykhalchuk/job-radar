"""Command-line interface for running pipelines, inspecting rankings, and exporting reports."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

from job_radar.domain.models import VacancyStatus
from job_radar.repositories.vacancy_repo import VacancyRepository
from job_radar.services.exporter import export_csv, export_html_report, export_json, export_xlsx
from job_radar.services.pipeline import RadarPipeline
from job_radar.sources.fixture_source import FixtureHtmlSource
from job_radar.sources.playwright_source import PlaywrightBoardSource

DEFAULT_FIXTURES = [
    ("board_alpha", "https://alpha.jobs.example/", Path("fixtures/board_alpha.html")),
    ("board_beta", "https://beta.jobs.example/", Path("fixtures/board_beta.html")),
]


def _default_db() -> Path:
    return Path(os.getenv("JOB_RADAR_DB_PATH", "data/job_radar.sqlite"))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="job-radar",
        description="Collect, deduplicate, score, and export remote developer vacancies.",
    )
    parser.add_argument("--db", type=Path, default=_default_db(), help="SQLite database path.")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run the collection and scoring pipeline.")
    run_p.add_argument("--source", choices=["fixtures", "playwright"], default="fixtures")
    run_p.add_argument("--url", action="append", default=[], help="Target URL for playwright mode.")
    run_p.add_argument("--min-score", type=int, default=0)
    run_p.add_argument("--out", type=Path, default=Path("out"))

    list_p = sub.add_parser("list", help="List top-ranked stored vacancies.")
    list_p.add_argument("--min-score", type=int, default=0)
    list_p.add_argument("--limit", type=int, default=20)

    status_p = sub.add_parser("mark", help="Update triage status of a stored vacancy.")
    status_p.add_argument("dedup_key")
    status_p.add_argument("status", choices=[s.value for s in VacancyStatus])

    sub.add_parser("stats", help="Print aggregate database statistics.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    repo = VacancyRepository(args.db)

    if args.command == "run":
        if args.source == "fixtures":
            sources = [
                FixtureHtmlSource(path, name=name, base_url=base_url)
                for name, base_url, path in DEFAULT_FIXTURES
                if path.exists()
            ]
        else:
            if not args.url:
                raise SystemExit("Pass at least one --url when using --source playwright.")
            sources = [PlaywrightBoardSource(args.url, name="playwright")]

        summary = RadarPipeline(repo).run(sources, min_score=args.min_score)
        vacancies = repo.list_vacancies(min_score=args.min_score, limit=500)
        export_json(vacancies, args.out / "vacancies.json")
        export_csv(vacancies, args.out / "vacancies.csv")
        export_xlsx(vacancies, args.out / "vacancies.xlsx", summary=summary)
        export_html_report(vacancies, args.out / "report.html", summary=summary)

        print(
            f"Run {summary.run_id}: collected={summary.collected_raw} "
            f"unique={summary.unique_after_dedup} new={summary.newly_inserted} "
            f"updated={summary.updated_existing} filtered={summary.blocked_or_filtered}"
        )
        print(f"Reports written to {args.out.resolve()}")
        return 0

    if args.command == "list":
        rows = repo.list_vacancies(min_score=args.min_score, limit=args.limit)
        for v in rows:
            print(f"[{v.score:3d}] {v.dedup_key} | {v.status.value:11s} | {v.company} — {v.title}")
        return 0

    if args.command == "mark":
        updated = repo.set_status(args.dedup_key, VacancyStatus(args.status))
        print("Updated." if updated else f"No vacancy found with key '{args.dedup_key}'.")
        return 0 if updated else 1

    if args.command == "stats":
        print(repo.stats())
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
