"""Normalization helpers for tracking-free URLs, remote flags, and multi-currency salaries."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from job_radar.domain.models import NormalizedVacancy, RawVacancy

_TRACKING_PARAM_PREFIXES = ("utm_", "ref", "fbclid", "gclid", "mc_", "src", "source")
_REMOTE_POSITIVE_RE = re.compile(r"\b(remote|віддалено|удаленно|work from home|wfh)\b", re.I)
_OFFICE_ONLY_RE = re.compile(
    r"\b(on-?site only|office only|relocation required|тільки офіс|без віддален)\b",
    re.I,
)
_NOISE_COMPANY_RE = re.compile(
    r"\b(llc|inc|ltd|gmbh|corp|corporation|limited|тов|фоп|пп)\b",
    re.I,
)
_SALARY_RANGE_RE = re.compile(
    r"(?P<sym_pre>[$€£₴])?\s*(?P<lo>\d[\d\s,.]*)\s*[–\-—toдо]+\s*(?P<sym_mid>[$€£₴])?\s*(?P<hi>\d[\d\s,.]*)\s*(?P<code>USD|EUR|GBP|UAH|грн)?",
    re.I,
)
_SALARY_SINGLE_RE = re.compile(
    r"(?P<sym>[$€£₴])?\s*(?P<val>\d[\d\s,.]*)\s*(?P<code>USD|EUR|GBP|UAH|грн)?",
    re.I,
)


def canonicalize_url(raw_url: str) -> str:
    """Strip tracking query params, fragments, and trailing slashes for reliable dedup."""
    parts = urlsplit(raw_url.strip())
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if not k.lower().startswith(_TRACKING_PARAM_PREFIXES)
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(kept), ""))


def _normalize_token(text: str) -> str:
    cleaned = _NOISE_COMPANY_RE.sub("", text.lower())
    return re.sub(r"[^a-zа-яіїєґ0-9]+", " ", cleaned).strip()


def compute_dedup_key(company: str, title: str) -> str:
    """Hash normalized company + role so cross-posted listings collapse into one record."""
    signature = f"{_normalize_token(company)}|{_normalize_token(title)}"
    return hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]


def _currency_from(symbol: str | None, code: str | None) -> str | None:
    if code:
        upper = code.upper()
        return "UAH" if upper == "ГРН" else upper
    return {"$": "USD", "€": "EUR", "£": "GBP", "₴": "UAH"}.get(symbol or "")


def _parse_int_amount(raw: str) -> int | None:
    base = raw.split(".")[0].split(",")[0] if "." in raw or "," in raw else raw
    digits = re.sub(r"[^\d]", "", base)
    # Treat "1 500" or "30,000" as thousands separators rather than truncating at the comma.
    if re.search(r"^\d{1,3}([,\s]\d{3})+$", raw.strip()):
        digits = re.sub(r"[^\d]", "", raw)
    if not digits:
        return None
    value = int(digits)
    return value if value >= 50 else None


def parse_salary(text: str) -> tuple[int | None, int | None, str | None]:
    """Extract (min, max, currency) from common EN/UA salary strings."""
    if not text or not text.strip():
        return None, None, None
    normalized = text.replace("\u00a0", " ")
    match = _SALARY_RANGE_RE.search(normalized)
    if match:
        symbol = match.group("sym_pre") or match.group("sym_mid")
        currency = _currency_from(symbol, match.group("code"))
        lo = _parse_int_amount(match.group("lo"))
        hi = _parse_int_amount(match.group("hi"))
        if lo is not None and hi is not None and currency:
            return min(lo, hi), max(lo, hi), currency
    single = _SALARY_SINGLE_RE.search(normalized)
    if single:
        currency = _currency_from(single.group("sym"), single.group("code"))
        val = _parse_int_amount(single.group("val"))
        if val is not None and currency:
            return val, val, currency
    return None, None, None


def detect_remote(location_text: str, description: str) -> bool:
    combined = f"{location_text} {description}"
    if _OFFICE_ONLY_RE.search(combined):
        return False
    return bool(_REMOTE_POSITIVE_RE.search(combined))


def normalize_vacancy(raw: RawVacancy) -> NormalizedVacancy:
    """Convert a scraped RawVacancy into a canonical deduplication-ready record."""
    sal_min, sal_max, currency = parse_salary(raw.salary_text)
    return NormalizedVacancy(
        dedup_key=compute_dedup_key(raw.company, raw.title),
        canonical_url=canonicalize_url(raw.url),
        source=raw.source,
        title=raw.title.strip(),
        company=raw.company.strip(),
        is_remote=detect_remote(raw.location_text, raw.description),
        location_text=raw.location_text.strip() or "Unspecified",
        salary_min=sal_min,
        salary_max=sal_max,
        currency=currency,
        description=raw.description.strip(),
        tags=sorted({tag.strip() for tag in raw.tags if tag.strip()}),
    )
