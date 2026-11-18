"""Press releases from PR Newswire: listing archive (for age-stratified sampling) and release pages.

The listing archive is paginated newest-first, so page number is a monotone proxy for age. We
binary-search page numbers to find each age bucket's page range instead of crawling everything.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

from ..common.config import NEWSWIRE_DELAY_S, USER_AGENT

BASE = "https://www.prnewswire.com"
LIST_URL = BASE + "/news-releases/news-releases-list/?page={page}&pagesize={size}"
PAGE_SIZE = 100
ET = ZoneInfo("America/New_York")

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_last_call = [0.0]


@dataclass(frozen=True)
class Listing:
    url: str
    title: str
    summary: str
    listed_at: datetime  # UTC, minute precision from the listing card


@dataclass(frozen=True)
class Release:
    url: str
    title: str
    published_at: datetime  # UTC, from the release page's <meta name="date">
    lang: str
    text: str


def _get(url: str, tries: int = 4) -> str:
    for attempt in range(tries):
        wait = NEWSWIRE_DELAY_S - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()
        try:
            r = _session.get(url, timeout=30)
            if r.status_code == 200:
                return r.text
            if r.status_code == 404:
                return ""
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    raise RuntimeError(f"failed to fetch {url} after {tries} tries")


def parse_et(stamp: str | None) -> datetime | None:
    """'Nov 17, 2026, 08:00 ET' -> aware UTC datetime. Returns None for other formats."""
    if not stamp:
        return None
    s = stamp.strip().removesuffix("ET").strip()
    try:
        local = datetime.strptime(s, "%b %d, %Y, %H:%M").replace(tzinfo=ET)
    except ValueError:
        return None
    return local.astimezone(timezone.utc)


def parse_listing(html: str) -> list[Listing]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Listing] = []
    for a in soup.select("a.newsreleaseconsolidatelink"):
        h3 = a.find("h3")
        if h3 is None or not a.get("href"):
            continue
        small = h3.find("small")
        stamp = small.get_text(strip=True) if small else None
        if small:
            small.extract()
        listed_at = parse_et(stamp)
        if listed_at is None:
            continue
        title = " ".join(h3.get_text(" ", strip=True).split())
        p = a.find("p")
        summary = " ".join(p.get_text(" ", strip=True).split()) if p else ""
        out.append(Listing(urljoin(BASE, a["href"]), title, summary, listed_at))
    return out


@lru_cache(maxsize=512)
def list_page(page: int, size: int = PAGE_SIZE) -> tuple[Listing, ...]:
    return tuple(parse_listing(_get(LIST_URL.format(page=page, size=size))))


def _age_h(dt: datetime, now: datetime) -> float:
    return (now - dt).total_seconds() / 3600


def first_page_at_least(age_h: float, now: datetime, max_page: int = 600) -> int:
    """Smallest page whose newest item is at least `age_h` hours old (empty pages count as infinitely old)."""
    lo, hi = 1, max_page
    while lo < hi:
        mid = (lo + hi) // 2
        items = list_page(mid)
        if not items or _age_h(items[0].listed_at, now) >= age_h:
            hi = mid
        else:
            lo = mid + 1
    return lo


def sample_bucket(lo_h: float, hi_h: float, now: datetime, n_pages: int, rng: random.Random) -> list[Listing]:
    """Listings aged [lo_h, hi_h) from up to n_pages random pages inside the bucket's page range."""
    start = max(1, first_page_at_least(lo_h, now) - 1)  # the page before can straddle the boundary
    end = first_page_at_least(hi_h, now)
    pages = list(range(start, end + 1))
    rng.shuffle(pages)
    out: list[Listing] = []
    for p in pages[:n_pages]:
        out.extend(x for x in list_page(p) if lo_h <= _age_h(x.listed_at, now) < hi_h)
    rng.shuffle(out)
    return out


def parse_release(url: str, html: str) -> Release | None:
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.find("meta", attrs={"name": "date"})
    body = soup.select_one("section.release-body")
    if meta is None or body is None or not meta.get("content"):
        return None
    try:
        published = datetime.fromisoformat(meta["content"].replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None
    html_tag = soup.find("html")
    lang = (html_tag.get("lang") if html_tag else "") or ""
    h1 = soup.find("h1")
    title = " ".join(h1.get_text(" ", strip=True).split()) if h1 else ""
    text = "\n".join(line for line in body.get_text("\n", strip=True).splitlines() if line.strip())
    return Release(url, title, published, lang.lower(), text)


def fetch_release(url: str) -> Release | None:
    html = _get(url)
    return parse_release(url, html) if html else None
