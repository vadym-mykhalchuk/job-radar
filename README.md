# Job Radar

![CI](https://github.com/vadym-mykhalchuk/job-radar/actions/workflows/ci.yml/badge.svg)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-Browser%20Automation-2EAD33?logo=playwright&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

Modular job-board collector, cross-source deduplicator, rule-based fit scorer, and multi-format exporter built with **Python 3.11, Playwright, Pydantic v2, SQLite, and openpyxl**.

Runs completely **offline** against synthetic HTML fixtures out of the box (no personal data, no external API keys, deterministic CI) and plugs into live JS-rendered pages via the `PlaywrightBoardSource` adapter.

## Screenshots

![Job Radar HTML digest report](docs/screenshots/digest-report.png)

| CLI Pipeline Run | Generated Excel Workbook (`.xlsx`) |
|---|---|
| ![Job Radar CLI run](docs/screenshots/cli-run.png) | ![Job Radar Excel export](docs/screenshots/excel-export.png) |

## Architecture

```mermaid
flowchart LR
    S1["FixtureHtmlSource (offline)"] --> P["RadarPipeline"]
    S2["PlaywrightBoardSource (headless Chromium)"] --> P
    P --> N["normalizer (URL, remote, salary)"]
    N --> D["deduplicator (company + role hash)"]
    D --> Sc["scorer (0-100 + explanations)"]
    Sc --> R["VacancyRepository (SQLite WAL)"]
    R --> E["exporters (XLSX / UTF-8-BOM CSV / JSON / HTML)"]
```

## Key engineering decisions

- **Fault-isolated sources:** each adapter runs inside a boundary so one broken or rate-limited board records an error in `pipeline_runs` without aborting the daily run.
- **Idempotent triage state:** re-running the pipeline updates descriptions, salaries, and alternate sources while preserving manual statuses (`shortlisted`, `applied`, `skipped`).
- **Cross-source deduplication:** strips tracking parameters (`utm_*`, `ref`, `fbclid`, `gclid`) and normalizes company suffixes (`LLC`, `Inc`, `ТОВ`, `ФОП`) so duplicates merge into a single record and keep the richest metadata.
- **Transparent ranking:** every score (`0–100`) ships with a plain-English breakdown (`+20 remote role`, `+21 stack match`, `-25 senior requirement`).
- **Lazy Playwright import:** core unit tests and non-browser installs stay lightweight; Chromium loads only when `PlaywrightBoardSource` runs.
- **Spreadsheet safety:** formula-prefix neutralization (`=`, `+`, `-`, `@`) and UTF-8-BOM CSV for clean Cyrillic rendering in Excel.

## Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate

pip install -e ".[dev]"
job-radar run --source fixtures --out out
job-radar list
job-radar stats
```

Generated artifacts in `out/`:
- `vacancies.xlsx` — styled workbook with `Vacancies` and `Run Summary` sheets
- `vacancies.csv` — UTF-8-BOM CSV
- `vacancies.json` — structured JSON array
- `report.html` — standalone ranked digest page

Run against live pages with Playwright:

```bash
playwright install chromium
job-radar run --source playwright --url "https://example.com/jobs" --out out
```

Update triage status across runs:

```bash
job-radar mark <dedup_key> applied
```

## Quality gates

```bash
ruff check src tests
pytest -m "not browser"   # core unit + integration suite (runs in CI)
pytest -m browser         # headless Chromium smoke test
```

## Roadmap

- Optional Google Sheets / Apps Script webhook push sink (see `.env.example`)
- YAML scoring profile loader for per-role presets
- Scheduled daily GitHub Actions workflow publishing a private digest artifact
