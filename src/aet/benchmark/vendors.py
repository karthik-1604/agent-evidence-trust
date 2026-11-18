"""Web search API adapters behind one interface.

Request contract, identical for every vendor: the question is sent as-is (no rewriting), at most
10 results, titles + snippets only, no page fetch. Each adapter records the vendor's own cost
report where the API returns one, so spend is measured rather than assumed.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field

import requests

from ..common.config import USER_AGENT

MAX_RESULTS = 10
TIMEOUT_S = 30


@dataclass
class SearchOutcome:
    status: str                      # ok | empty | error | timeout | rate_limited
    results: list[dict] = field(default_factory=list)   # rank, url, title, snippet, published_date
    latency_ms: float | None = None
    error: str = ""
    request: dict = field(default_factory=dict)          # payload sent, without credentials
    raw_sha256: str = ""
    raw: dict | None = None
    provider_cost: dict = field(default_factory=dict)    # whatever the vendor reports (credits, dollars)
    est_cost_usd: float | None = None


class Vendor:
    name: str = ""
    key_env: str = ""
    config: dict = {}

    def _key(self) -> str:
        key = os.environ.get(self.key_env)
        if not key:
            raise RuntimeError(f"{self.key_env} is not set")
        return key

    def _post(self, url: str, headers: dict, payload: dict) -> SearchOutcome:
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT, **headers}
        t0 = time.perf_counter()
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT_S)
        except requests.Timeout:
            return SearchOutcome("timeout", request=payload, error=f"timeout after {TIMEOUT_S}s")
        except requests.RequestException as e:
            return SearchOutcome("error", request=payload, error=str(e)[:300])
        latency = (time.perf_counter() - t0) * 1000
        if r.status_code == 429:
            return SearchOutcome("rate_limited", request=payload, latency_ms=latency, error=r.text[:300])
        if r.status_code != 200:
            return SearchOutcome("error", request=payload, latency_ms=latency, error=f"HTTP {r.status_code}: {r.text[:300]}")
        try:
            raw = r.json()
        except ValueError:
            return SearchOutcome("error", request=payload, latency_ms=latency, error="non-JSON response")
        out = SearchOutcome("ok", request=payload, latency_ms=latency, raw=raw,
                            raw_sha256=hashlib.sha256(r.content).hexdigest())
        out.results = self.parse(raw)[:MAX_RESULTS]
        if not out.results:
            out.status = "empty"
        out.provider_cost, out.est_cost_usd = self.cost(raw)
        return out

    def search(self, query: str) -> SearchOutcome:  # pragma: no cover - network
        raise NotImplementedError

    def parse(self, raw: dict) -> list[dict]:
        raise NotImplementedError

    def cost(self, raw: dict) -> tuple[dict, float | None]:
        return {}, None


class Tavily(Vendor):
    name, key_env = "tavily", "TAVILY_API_KEY"
    config = {"search_depth": "basic", "topic": "general"}
    USD_PER_CREDIT = 0.008  # pay-as-you-go list price; the free monthly credits cost $0

    def search(self, query: str) -> SearchOutcome:
        payload = {"query": query, "max_results": MAX_RESULTS, **self.config,
                   "include_answer": False, "include_raw_content": False,
                   "include_published_date": True, "include_usage": True}
        return self._post("https://api.tavily.com/search",
                          {"Authorization": f"Bearer {self._key()}"}, payload)

    def parse(self, raw: dict) -> list[dict]:
        return [{"rank": i, "url": r.get("url", ""), "title": r.get("title", ""),
                 "snippet": r.get("content", ""), "published_date": r.get("published_date")}
                for i, r in enumerate(raw.get("results") or [], 1)]

    def cost(self, raw: dict) -> tuple[dict, float | None]:
        usage = raw.get("usage") or {}
        credits = usage.get("credits")
        return usage, (credits * self.USD_PER_CREDIT if isinstance(credits, (int, float)) else None)


class Exa(Vendor):
    name, key_env = "exa", "EXA_API_KEY"
    config = {"type": "auto", "contents": {"highlights": {"maxCharacters": 500}}}

    def search(self, query: str) -> SearchOutcome:
        payload = {"query": query, "numResults": MAX_RESULTS, **self.config}
        return self._post("https://api.exa.ai/search", {"x-api-key": self._key()}, payload)

    def parse(self, raw: dict) -> list[dict]:
        out = []
        for i, r in enumerate(raw.get("results") or [], 1):
            highlights = r.get("highlights") or []
            snippet = " … ".join(h for h in highlights if isinstance(h, str))
            out.append({"rank": i, "url": r.get("url", ""), "title": r.get("title") or "",
                        "snippet": snippet, "published_date": r.get("publishedDate")})
        return out

    def cost(self, raw: dict) -> tuple[dict, float | None]:
        c = raw.get("costDollars") or {}
        total = c.get("total") if isinstance(c, dict) else None
        return (c if isinstance(c, dict) else {"costDollars": c}), (float(total) if isinstance(total, (int, float)) else None)


class Serper(Vendor):
    name, key_env = "serper", "SERPER_API_KEY"
    config = {"endpoint": "search"}
    USD_PER_CREDIT = 0.001  # list price of the smallest paid pack; the free trial credits cost $0

    def search(self, query: str) -> SearchOutcome:
        payload = {"q": query, "num": MAX_RESULTS}
        return self._post("https://google.serper.dev/search", {"X-API-KEY": self._key()}, payload)

    def parse(self, raw: dict) -> list[dict]:
        return [{"rank": i, "url": r.get("link", ""), "title": r.get("title", ""),
                 "snippet": r.get("snippet", ""), "published_date": r.get("date")}
                for i, r in enumerate(raw.get("organic") or [], 1)]

    def cost(self, raw: dict) -> tuple[dict, float | None]:
        credits = raw.get("credits")
        return {"credits": credits}, (credits * self.USD_PER_CREDIT if isinstance(credits, (int, float)) else None)


VENDORS: dict[str, type[Vendor]] = {v.name: v for v in (Tavily, Exa, Serper)}


def config_hash(vendor: Vendor) -> str:
    return hashlib.sha1(json.dumps(vendor.config, sort_keys=True).encode()).hexdigest()[:8]
