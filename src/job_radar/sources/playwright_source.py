"""Playwright-backed source for JavaScript-rendered job boards with polite retries."""

from __future__ import annotations

import time

from job_radar.domain.models import RawVacancy
from job_radar.sources.html_parser import parse_job_cards


class PlaywrightBoardSource:
    """Loads one or more URLs (including file:// URIs) in headless Chromium."""

    def __init__(
        self,
        urls: list[str],
        *,
        name: str,
        wait_selector: str = "article.job-card",
        timeout_ms: int = 15_000,
        rate_limit_seconds: float = 1.0,
        max_retries: int = 2,
    ) -> None:
        self._urls = urls
        self.name = name
        self._wait_selector = wait_selector
        self._timeout_ms = timeout_ms
        self._rate_limit_seconds = rate_limit_seconds
        self._max_retries = max_retries

    def fetch(self) -> list[RawVacancy]:
        # Import lazily so core CLI/tests without Chromium installed still work smoothly.
        from playwright.sync_api import sync_playwright

        collected: list[RawVacancy] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="JobRadarBot/0.1 (+https://github.com/vadym-mykhalchuk/job-radar)"
            )
            page = context.new_page()
            try:
                for idx, url in enumerate(self._urls):
                    if idx > 0 and self._rate_limit_seconds > 0:
                        time.sleep(self._rate_limit_seconds)
                    html = self._load_with_retries(page, url)
                    collected.extend(parse_job_cards(html, source_name=self.name, base_url=url))
            finally:
                browser.close()
        return collected

    def _load_with_retries(self, page: object, url: str) -> str:
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=self._timeout_ms)
                page.wait_for_selector(self._wait_selector, timeout=self._timeout_ms)
                return str(page.content())
            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error
