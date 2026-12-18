"""SQLite repository storing canonical vacancies, status lifecycle, and run history."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from job_radar.domain.models import NormalizedVacancy, RunSummary, VacancyStatus

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS vacancies (
    dedup_key TEXT PRIMARY KEY,
    canonical_url TEXT NOT NULL,
    source TEXT NOT NULL,
    alternate_sources_json TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    is_remote INTEGER NOT NULL,
    location_text TEXT NOT NULL,
    salary_min INTEGER,
    salary_max INTEGER,
    currency TEXT,
    description TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    score INTEGER NOT NULL,
    score_reasons_json TEXT NOT NULL,
    status TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_vacancies_score
    ON vacancies (score DESC, last_seen_at DESC);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    collected_raw INTEGER NOT NULL,
    unique_after_dedup INTEGER NOT NULL,
    newly_inserted INTEGER NOT NULL,
    updated_existing INTEGER NOT NULL,
    blocked_or_filtered INTEGER NOT NULL,
    source_errors_json TEXT NOT NULL
);
"""


class VacancyRepository:
    """Idempotent persistence layer preserving manual status changes across reruns."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self._db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def upsert(self, vacancy: NormalizedVacancy) -> bool:
        """Insert a new vacancy or refresh metadata. Returns True if newly inserted."""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT status, first_seen_at, alternate_sources_json FROM vacancies "
                "WHERE dedup_key = ?",
                (vacancy.dedup_key,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO vacancies (
                        dedup_key, canonical_url, source, alternate_sources_json,
                        title, company, is_remote, location_text,
                        salary_min, salary_max, currency, description, tags_json,
                        score, score_reasons_json, status, first_seen_at, last_seen_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        vacancy.dedup_key,
                        vacancy.canonical_url,
                        vacancy.source,
                        json.dumps(vacancy.alternate_sources),
                        vacancy.title,
                        vacancy.company,
                        int(vacancy.is_remote),
                        vacancy.location_text,
                        vacancy.salary_min,
                        vacancy.salary_max,
                        vacancy.currency,
                        vacancy.description,
                        json.dumps(vacancy.tags),
                        vacancy.score,
                        json.dumps(vacancy.score_reasons),
                        vacancy.status.value,
                        vacancy.first_seen_at.isoformat(),
                        vacancy.last_seen_at.isoformat(),
                    ),
                )
                return True

            merged_alts = sorted(
                {
                    *json.loads(existing["alternate_sources_json"]),
                    *vacancy.alternate_sources,
                }
            )
            # Keep the user's triage status (e.g. applied/skipped) intact across scheduled reruns.
            conn.execute(
                """
                UPDATE vacancies
                SET alternate_sources_json = ?,
                    location_text = ?,
                    is_remote = ?,
                    salary_min = COALESCE(?, salary_min),
                    salary_max = COALESCE(?, salary_max),
                    currency = COALESCE(?, currency),
                    description = ?,
                    tags_json = ?,
                    score = ?,
                    score_reasons_json = ?,
                    last_seen_at = ?
                WHERE dedup_key = ?
                """,
                (
                    json.dumps(merged_alts),
                    vacancy.location_text,
                    int(vacancy.is_remote),
                    vacancy.salary_min,
                    vacancy.salary_max,
                    vacancy.currency,
                    vacancy.description,
                    json.dumps(vacancy.tags),
                    vacancy.score,
                    json.dumps(vacancy.score_reasons),
                    vacancy.last_seen_at.isoformat(),
                    vacancy.dedup_key,
                ),
            )
            return False

    def record_run(self, summary: RunSummary) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pipeline_runs (
                    run_id, started_at, collected_raw, unique_after_dedup,
                    newly_inserted, updated_existing, blocked_or_filtered, source_errors_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary.run_id,
                    summary.started_at.isoformat(),
                    summary.collected_raw,
                    summary.unique_after_dedup,
                    summary.newly_inserted,
                    summary.updated_existing,
                    summary.blocked_or_filtered,
                    json.dumps(summary.source_errors),
                ),
            )

    def list_vacancies(
        self,
        *,
        min_score: int = 0,
        status: VacancyStatus | None = None,
        limit: int = 100,
    ) -> list[NormalizedVacancy]:
        clauses = ["score >= ?"]
        params: list[object] = [min_score]
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        params.append(max(1, min(limit, 500)))
        sql = (
            "SELECT * FROM vacancies WHERE "
            + " AND ".join(clauses)
            + " ORDER BY score DESC, last_seen_at DESC LIMIT ?"
        )
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_model(row) for row in rows]

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM vacancies").fetchone()[0]
            remote = conn.execute(
                "SELECT COUNT(*) FROM vacancies WHERE is_remote = 1"
            ).fetchone()[0]
            high_fit = conn.execute(
                "SELECT COUNT(*) FROM vacancies WHERE score >= 70"
            ).fetchone()[0]
            runs = conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
        return {"total": total, "remote": remote, "high_fit_70_plus": high_fit, "runs": runs}

    def set_status(self, dedup_key: str, status: VacancyStatus) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE vacancies SET status = ? WHERE dedup_key = ?",
                (status.value, dedup_key),
            )
        return cur.rowcount > 0

    @staticmethod
    def _row_to_model(row: sqlite3.Row) -> NormalizedVacancy:
        return NormalizedVacancy(
            dedup_key=row["dedup_key"],
            canonical_url=row["canonical_url"],
            source=row["source"],
            alternate_sources=json.loads(row["alternate_sources_json"]),
            title=row["title"],
            company=row["company"],
            is_remote=bool(row["is_remote"]),
            location_text=row["location_text"],
            salary_min=row["salary_min"],
            salary_max=row["salary_max"],
            currency=row["currency"],
            description=row["description"],
            tags=json.loads(row["tags_json"]),
            score=row["score"],
            score_reasons=json.loads(row["score_reasons_json"]),
            status=VacancyStatus(row["status"]),
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
        )
