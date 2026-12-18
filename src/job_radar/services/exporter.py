"""Exporters for styled Excel, UTF-8-BOM CSV, JSON, and a standalone HTML digest report."""

from __future__ import annotations

import csv
import html
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from job_radar.domain.models import NormalizedVacancy, RunSummary

_HEADER_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def _format_salary(v: NormalizedVacancy) -> str:
    if v.salary_min is None or v.currency is None:
        return "—"
    if v.salary_min == v.salary_max:
        return f"{v.salary_min} {v.currency}"
    return f"{v.salary_min}–{v.salary_max} {v.currency}"


def export_json(vacancies: Sequence[NormalizedVacancy], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [v.model_dump(mode="json") for v in vacancies]
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def export_csv(vacancies: Sequence[NormalizedVacancy], path: Path) -> Path:
    """Write Excel-friendly UTF-8-BOM CSV with formula-injection neutralization."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "score",
                "status",
                "title",
                "company",
                "remote",
                "salary",
                "source",
                "also_on",
                "url",
                "reasons",
            ]
        )
        for v in vacancies:
            writer.writerow(
                [
                    v.score,
                    v.status.value,
                    _safe_cell(v.title),
                    _safe_cell(v.company),
                    "yes" if v.is_remote else "no",
                    _format_salary(v),
                    _safe_cell(v.source),
                    _safe_cell(", ".join(v.alternate_sources)),
                    _safe_cell(v.canonical_url),
                    _safe_cell("; ".join(v.score_reasons)),
                ]
            )
    return path


def export_xlsx(
    vacancies: Sequence[NormalizedVacancy],
    path: Path,
    *,
    summary: RunSummary | None = None,
) -> Path:
    """Write a two-sheet styled Excel workbook (Vacancies + optional Run Summary)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Vacancies"
    headers = [
        "Score",
        "Status",
        "Title",
        "Company",
        "Remote",
        "Salary",
        "Source",
        "Also Seen On",
        "URL",
        "Score Breakdown",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
    for v in vacancies:
        ws.append(
            [
                v.score,
                v.status.value,
                _safe_cell(v.title),
                _safe_cell(v.company),
                "Yes" if v.is_remote else "No",
                _format_salary(v),
                _safe_cell(v.source),
                _safe_cell(", ".join(v.alternate_sources)),
                _safe_cell(v.canonical_url),
                _safe_cell("; ".join(v.score_reasons)),
            ]
        )
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    widths = [8, 13, 38, 24, 9, 18, 14, 16, 44, 52]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    if summary is not None:
        s_ws = wb.create_sheet("Run Summary")
        s_ws.append(["Metric", "Value"])
        for col_idx in (1, 2):
            s_ws.cell(row=1, column=col_idx).fill = _HEADER_FILL
            s_ws.cell(row=1, column=col_idx).font = _HEADER_FONT
        for row in [
            ["Run ID", summary.run_id],
            ["Started At (UTC)", summary.started_at.isoformat()],
            ["Raw Collected", summary.collected_raw],
            ["Unique After Dedup", summary.unique_after_dedup],
            ["Newly Inserted", summary.newly_inserted],
            ["Updated Existing", summary.updated_existing],
            ["Blocked / Filtered", summary.blocked_or_filtered],
            ["Source Errors", len(summary.source_errors)],
        ]:
            s_ws.append(row)
        s_ws.column_dimensions["A"].width = 24
        s_ws.column_dimensions["B"].width = 36

    wb.save(path)
    return path


def export_html_report(
    vacancies: Sequence[NormalizedVacancy],
    path: Path,
    *,
    summary: RunSummary | None = None,
) -> Path:
    """Render a zero-dependency static HTML digest ready to open in any browser."""
    path.parent.mkdir(parents=True, exist_ok=True)
    total = len(vacancies)
    remote_count = sum(1 for v in vacancies if v.is_remote)
    high_fit = sum(1 for v in vacancies if v.score >= 70)
    dedup_saved = (summary.collected_raw - summary.unique_after_dedup) if summary else 0

    rows_html = []
    for v in vacancies:
        badge_cls = "hi" if v.score >= 80 else ("mid" if v.score >= 60 else "low")
        sources = html.escape(", ".join([v.source, *v.alternate_sources]))
        reasons = html.escape(" · ".join(v.score_reasons))
        rows_html.append(
            f"""
            <tr>
              <td><span class="pill {badge_cls}">{v.score}</span></td>
              <td>
                <a href="{html.escape(v.canonical_url)}" target="_blank" rel="noopener">
                  {html.escape(v.title)}
                </a>
                <div class="sub">{reasons}</div>
              </td>
              <td>{html.escape(v.company)}</td>
              <td>{"Remote" if v.is_remote else html.escape(v.location_text)}</td>
              <td>{html.escape(_format_salary(v))}</td>
              <td>{sources}</td>
            </tr>"""
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Job Radar — Ranked Vacancy Digest</title>
  <style>
    body {{
      margin: 0; font-family: Inter, system-ui, -apple-system, sans-serif;
      background: #0b1120; color: #e2e8f0;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; padding: 32px 20px; }}
    h1 {{ margin: 0 0 6px; font-size: 28px; }}
    .lead {{ margin: 0 0 24px; color: #94a3b8; font-size: 14px; }}
    .kpis {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 24px;
    }}
    .kpi {{
      background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 16px;
    }}
    .kpi .label {{ font-size: 12px; color: #94a3b8; text-transform: uppercase; }}
    .kpi .val {{ font-size: 28px; font-weight: 700; margin-top: 6px; }}
    .card {{
      background: #111827; border: 1px solid #1f2937; border-radius: 12px; overflow: hidden;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
    th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #1f2937; }}
    th {{ background: #1e293b; color: #cbd5e1; font-size: 12px; text-transform: uppercase; }}
    a {{ color: #38bdf8; text-decoration: none; font-weight: 600; }}
    a:hover {{ text-decoration: underline; }}
    .sub {{ font-size: 12px; color: #94a3b8; margin-top: 3px; }}
    .pill {{
      display: inline-block; min-width: 36px; text-align: center; padding: 4px 8px;
      border-radius: 999px; font-weight: 700; font-size: 12px;
    }}
    .hi {{ background: #064e3b; color: #6ee7b7; }}
    .mid {{ background: #78350f; color: #fcd34d; }}
    .low {{ background: #334155; color: #cbd5e1; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Job Radar — Ranked Vacancy Digest</h1>
    <p class="lead">Deduplicated, remote-checked, and scored vacancies exported from SQLite.</p>
    <div class="kpis">
      <div class="kpi">
        <div class="label">Ranked Vacancies</div><div class="val">{total}</div>
      </div>
      <div class="kpi">
        <div class="label">Remote Roles</div><div class="val">{remote_count}</div>
      </div>
      <div class="kpi">
        <div class="label">High Fit (70+)</div><div class="val">{high_fit}</div>
      </div>
      <div class="kpi">
        <div class="label">Duplicates Merged</div><div class="val">{dedup_saved}</div>
      </div>
    </div>
    <div class="card">
      <table>
        <thead>
          <tr>
            <th>Score</th><th>Role &amp; Breakdown</th><th>Company</th>
            <th>Location</th><th>Salary</th><th>Sources</th>
          </tr>
        </thead>
        <tbody>{"".join(rows_html)}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")
    return path
