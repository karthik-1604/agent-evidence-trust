"""Minimal client for OpenAI-compatible chat endpoints (Groq, Gemini).

Model names change often, so models are resolved at run time from each provider's model list
(overridable by environment variable) and the resolved name is stored with every question.
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
}


def _auth(provider: str) -> tuple[str, dict]:
    base, key_env = PROVIDERS[provider]
    key = os.environ.get(key_env)
    if not key:
        raise RuntimeError(f"{key_env} is not set")
    return base, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def list_models(provider: str) -> list[str]:
    base, headers = _auth(provider)
    r = requests.get(f"{base}/models", headers=headers, timeout=30)
    r.raise_for_status()
    return [m["id"].removeprefix("models/") for m in r.json().get("data", [])]


# Token usage per model for the current process: {model: [prompt_tokens, completion_tokens, calls]}
USAGE: dict[str, list[int]] = {}


def require_model(provider: str, env_var: str, pinned: str) -> str:
    """Return the pinned model (or a deliberate env override) after checking it is available.
    Never falls back to a different model: a silent switch could change cost and results."""
    name = os.environ.get(env_var) or pinned
    available = list_models(provider)
    if name not in available:
        raise RuntimeError(f"{provider} model '{name}' is not available to this key. "
                           f"Pick one deliberately (set {env_var}). Available: {sorted(available)}")
    return name


def spend_report(prices: dict[str, tuple[float, float]]) -> list[str]:
    lines, total = [], 0.0
    for model, (pin, pout, calls) in sorted(USAGE.items()):
        p_in, p_out = prices.get(model, (0.0, 0.0))
        usd = pin / 1e6 * p_in + pout / 1e6 * p_out
        total += usd
        lines.append(f"| `{model}` | {calls} | {pin:,} | {pout:,} | ${usd:.4f} |")
    return ["| model | calls | input tokens | output tokens | est. list-price cost |",
            "|---|---|---|---|---|", *lines, f"| **total** | | | | **${total:.4f}** |"]


def chat(provider: str, model: str, messages: list[dict], *, json_mode: bool = False,
         max_tokens: int = 1024, temperature: float = 0.0, tries: int = 4,
         timeout_s: float = 180, extra: dict | None = None) -> str:
    """Return the message content. Raises RuntimeError on persistent failure or empty content,
    so callers never mistake a failed call for a real (empty) answer."""
    base, headers = _auth(provider)
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    payload.update(extra or {})
    for attempt in range(tries):
        try:
            r = requests.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=timeout_s)
        except (requests.Timeout, requests.ConnectionError):
            time.sleep(2 ** attempt * 5)
            continue
        if r.status_code == 200:
            body = r.json()
            usage = body.get("usage") or {}
            u = USAGE.setdefault(model, [0, 0, 0])
            u[0] += int(usage.get("prompt_tokens") or 0)
            u[1] += int(usage.get("completion_tokens") or 0)  # includes reasoning tokens where reported
            u[2] += 1
            content = (body["choices"][0]["message"].get("content") or "").strip()
            if not content:
                raise RuntimeError(f"{provider} {model} returned empty content")
            return content
        if r.status_code in (429, 500, 502, 503, 504):
            retry_after = r.headers.get("retry-after")
            delay = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else 2 ** attempt * 2
            time.sleep(min(delay, 120))
            continue
        raise RuntimeError(f"{provider} {r.status_code}: {r.text[:500]}")
    raise RuntimeError(f"{provider} still failing after {tries} tries")


def parse_json(text: str) -> dict:
    """Parse a JSON object, tolerating code fences or text around it."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))
