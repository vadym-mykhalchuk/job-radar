"""Browser smoke test verifying PlaywrightBoardSource against a local HTML fixture."""

from pathlib import Path

import pytest

from job_radar.sources.playwright_source import PlaywrightBoardSource

FIXTURE_FILE = Path(__file__).resolve().parent.parent / "fixtures" / "board_alpha.html"


@pytest.mark.browser
def test_playwright_source_reads_local_fixture() -> None:
    pytest.importorskip("playwright.sync_api")
    source = PlaywrightBoardSource(
        [FIXTURE_FILE.resolve().as_uri()],
        name="local_playwright",
        rate_limit_seconds=0.0,
    )
    items = source.fetch()
    assert len(items) == 4
    assert items[0].company == "Northwind Cloud LLC"
