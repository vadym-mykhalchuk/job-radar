"""Dependency-free HTML card parser reading semantic data-* job board markup."""

from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urljoin

from job_radar.domain.models import RawVacancy


class _JobCardParser(HTMLParser):
    """Extracts `<article class="job-card" ...>` blocks using Python's stdlib HTMLParser."""

    def __init__(self, source_name: str, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self._source_name = source_name
        self._base_url = base_url
        self.items: list[RawVacancy] = []
        self._card: dict[str, str] | None = None
        self._field: str | None = None
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())
        if tag == "article" and "job-card" in classes:
            self._card = {"tags": attr_map.get("data-tags", "")}
            return
        if self._card is None:
            return
        if tag == "a" and "job-link" in classes:
            self._card["url"] = urljoin(self._base_url, attr_map.get("href", ""))
            self._field = "title"
            self._buffer = []
        elif "job-company" in classes:
            self._field = "company"
            self._buffer = []
        elif "job-location" in classes:
            self._field = "location_text"
            self._buffer = []
        elif "job-salary" in classes:
            self._field = "salary_text"
            self._buffer = []
        elif "job-desc" in classes:
            self._field = "description"
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._field is not None:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return
        if self._field is not None and tag in {"a", "span", "div", "p", "h2", "h3"}:
            self._card[self._field] = " ".join("".join(self._buffer).split())
            self._field = None
            self._buffer = []
        if tag == "article":
            title = self._card.get("title", "")
            company = self._card.get("company", "")
            url = self._card.get("url", "")
            if title and company and url:
                raw_tags = self._card.get("tags", "")
                self.items.append(
                    RawVacancy(
                        source=self._source_name,
                        title=title,
                        company=company,
                        url=url,
                        location_text=self._card.get("location_text", ""),
                        salary_text=self._card.get("salary_text", ""),
                        description=self._card.get("description", ""),
                        tags=[t.strip() for t in raw_tags.split(",") if t.strip()],
                    )
                )
            self._card = None


def parse_job_cards(html: str, *, source_name: str, base_url: str) -> list[RawVacancy]:
    """Parse all semantic `.job-card` articles from an HTML page."""
    parser = _JobCardParser(source_name=source_name, base_url=base_url)
    parser.feed(html)
    return parser.items
