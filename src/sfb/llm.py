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


def _version(name: str) -> tuple[float, ...]:
    return tuple(float(x) for x in re.findall(r"\d+(?:\.\d+)?", name)) or (0.0,)


def pick_model(provider: str, env_var: str, preferences: list[str]) -> str:
    """Env override, else the first preference regex with a match (highest version wins within it)."""
    if os.environ.get(env_var):
        return os.environ[env_var]
    available = list_models(provider)
    for pattern in preferences:
        hits = [m for m in available if re.fullmatch(pattern, m)]
        if hits:
            return max(hits, key=_version)
    raise RuntimeError(f"no {provider} model matches {preferences}; available: {available}")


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
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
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
