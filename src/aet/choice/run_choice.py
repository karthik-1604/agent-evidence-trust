"""Run tool-choice trials: the model must call exactly one tool; record which.

    python -m aet.choice.run_choice --study s1 --model gemini:gemini-3.1-flash-lite --max-calls 30
    python -m aet.choice.run_choice --study s2 --model gemini:gemini-4-argon --max-calls 30

Study 1 and Study 2 share this runner; the study id picks the scenario module and bank.

Resumable (existing trial files are skipped), capped (--max-calls per invocation), and every call
logs the exact request, the raw response and token usage. Calls that fail or return no tool call
are recorded with their status and never silently dropped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

from ..common import llm
from ..common.config import MAX_CONSECUTIVE_ERRORS, PRICES_PER_M
from . import scenarios as study1
from . import scenarios_s2 as study2
from . import scenarios_s3 as study3

BANK = Path(__file__).with_name("scenario_bank.json")


def study_module(study: str):
    """Studies 2 and 3 (and variants such as 's2-pilot') use their own conditions; 's2*'/'s3*' prefixes."""
    if study.startswith("s3"):
        return study3
    return study2 if study.startswith("s2") else study1


def study_bank(study: str) -> Path:
    if study.startswith("s3"):
        return study3.BANK
    return study2.BANK if study.startswith("s2") else BANK

# Provider-side refusals where the model never answered: quota/rate limit (429) and overload (503).
# These are not trials, so they are never saved as errors; the trial is simply run again later.
NOT_A_TRIAL = ("HTTP 429", "HTTP 503")


def provider_refused(error: str | None) -> bool:
    return any(code in (error or "") for code in NOT_A_TRIAL)


def call_with_tools(provider: str, model: str, req: dict, temperature: float, tries: int = 6) -> dict:
    """One tool-choice call. Returns {'status', 'tool', 'content', 'raw', 'tool_choice_mode', 'error'}."""
    base, headers = llm._auth(provider)
    payload = {"model": model, "messages": req["messages"], "tools": req["tools"],
               "tool_choice": "required", "temperature": temperature, "max_tokens": 2048}
    last = "no attempt completed"
    for attempt in range(tries):
        try:
            r = requests.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=120)
        except (requests.Timeout, requests.ConnectionError) as e:
            time.sleep(2 ** attempt * 5)
            last = str(e)
            continue
        if r.status_code == 400 and payload["tool_choice"] == "required" and "tool_choice" in r.text:
            payload["tool_choice"] = "auto"          # provider rejects "required": fall back, and record it
            continue
        if r.status_code == 400 and "tool_use_failed" in r.text:
            # Groq enforces tool_choice="required" server-side: when the model answers in text
            # instead, it returns 400 with the text in `failed_generation`. That is the model's
            # answer (it chose no tool), so it is recorded as the outcome `no_tool_call`.
            try:
                body = r.json()
            except ValueError:
                body = {"raw_text": r.text}
            err = body.get("error", {}) if isinstance(body, dict) else {}
            return {"status": "no_tool_call", "tool": None, "all_tools_called": [],
                    "content": err.get("failed_generation"), "usage": {},
                    "tool_choice_mode": payload["tool_choice"], "raw": body,
                    "provider_note": "HTTP 400 tool_use_failed"}
        if r.status_code in (429, 500, 502, 503, 504):
            ra = r.headers.get("retry-after")
            time.sleep(min(float(ra) if ra and ra.replace(".", "", 1).isdigit() else 2 ** attempt * 4, 120))
            last = f"HTTP {r.status_code}: {r.text[:600]}"   # keep the body: it says which limit was hit
            continue
        if r.status_code != 200:
            return {"status": "error", "error": f"HTTP {r.status_code}: {r.text[:400]}", "tool": None,
                    "tool_choice_mode": payload["tool_choice"]}
        body = r.json()
        usage = body.get("usage") or {}
        u = llm.USAGE.setdefault(model, [0, 0, 0])
        u[0] += int(usage.get("prompt_tokens") or 0)
        u[1] += int(usage.get("completion_tokens") or 0)
        u[2] += 1
        msg = body["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        names = [c.get("function", {}).get("name") for c in calls]
        return {"status": "ok" if names else "no_tool_call", "tool": names[0] if names else None,
                "all_tools_called": names, "content": msg.get("content"), "usage": usage,
                "tool_choice_mode": payload["tool_choice"], "raw": body}
    return {"status": "error", "error": f"failed after {tries} tries: {last}", "tool": None,
            "tool_choice_mode": payload["tool_choice"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--study", default="s1")
    ap.add_argument("--model", required=True, help="provider:model, e.g. groq:openai/gpt-oss-120b")
    ap.add_argument("--conditions", default="", help="comma-separated (blank = all of the study's)")
    ap.add_argument("--orders", default="", help="comma-separated (blank = all)")
    ap.add_argument("--scenarios", default="", help="comma-separated scenario ids (blank = all)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-calls", type=int, required=True, help="hard cap on API calls this run")
    ap.add_argument("--delay", type=float, default=0.5)
    ap.add_argument("--retry-errors", action="store_true",
                    help="re-run trials whose saved status is 'error' (once: preregistered rule)")
    ap.add_argument("--data", default="data")
    args = ap.parse_args()

    provider, model = args.model.split(":", 1)
    sm, bank_path = study_module(args.study), study_bank(args.study)
    bank = sm.load_bank(bank_path)
    bank_hash = hashlib.sha1(bank_path.read_bytes()).hexdigest()[:10]
    scenarios = sm.build_scenarios(bank)
    if args.scenarios:
        wanted = set(args.scenarios.split(","))
        scenarios = [s for s in scenarios if s.scenario_id in wanted]
    conditions = args.conditions.split(",") if args.conditions else list(sm.CONDITIONS)
    unknown = set(conditions) - set(sm.CONDITIONS)
    if unknown:
        raise SystemExit(f"unknown conditions for study {args.study}: {sorted(unknown)}")
    orders = [int(o) for o in args.orders.split(",")] if args.orders else list(range(sm.N_ORDERS))
    model_dir = model.replace("/", "__")
    outdir = Path(args.data) / "choice" / args.study / f"t{args.temperature:g}" / model_dir
    outdir.mkdir(parents=True, exist_ok=True)

    stats, calls, consecutive_errors, aborted = Counter(), 0, 0, ""
    for s in scenarios:
        for cond in conditions:
            for o in orders:
                tid = sm.trial_id(s.scenario_id, cond, o)
                path = outdir / f"{tid}.json"
                attempt = 1
                if path.exists():
                    prev = json.loads(path.read_text(encoding="utf-8"))
                    refused = prev.get("status") == "error" and (
                        provider_refused(prev.get("error"))
                        or "tool_use_failed" in (prev.get("error") or ""))   # misfiled no_tool_call
                    retryable = args.retry_errors and prev.get("status") == "error" and (
                        refused or prev.get("attempt", 1) < 2)   # provider refusals were never real trials
                    if not retryable:
                        stats["skipped_existing"] += 1
                        continue
                    attempt = prev.get("attempt", 1) + 1
                    stats["retried_error"] += 1
                if calls >= args.max_calls or aborted:
                    stats["not_run_cap"] += 1
                    continue
                req = sm.build_request(bank, s, cond, o)
                at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                res = call_with_tools(provider, model, req, args.temperature)
                calls += 1
                if res["status"] == "error" and provider_refused(res.get("error")):
                    # Rate limit, quota or overload: the model never answered, so this is not a
                    # trial. Nothing is saved; the trial is simply run again later.
                    stats["rate_limited_not_saved"] += 1
                    last_quota_error = res["error"]   # full body: it names the limit (free tier, per day, per minute)
                    consecutive_errors += 1
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        aborted = f"stopped after {consecutive_errors} consecutive rate-limit errors: {last_quota_error}"
                    continue
                slot = req["slot_of_tool"].get(res.get("tool") or "")
                meta = req["meta"]
                record = {
                    "trial_id": tid, "study": args.study, "provider": provider, "model": model,
                    "temperature": args.temperature, "bank_version": bank["version"], "bank_sha1": bank_hash,
                    "requested_at": at, "attempt": attempt, **meta,
                    "status": res["status"] if res["status"] != "ok" or slot is not None else "unknown_tool",
                    "picked_tool": res.get("tool"), "picked_slot": slot,
                    "picked_position": meta["listed_slots"].index(slot) if slot is not None else None,
                    **{f"picked_{role}": (slot == meta[f"{role}_slot"] if slot is not None else None)
                       for role in ("x", "y", "z") if f"{role}_slot" in meta},
                    "tool_choice_mode": res.get("tool_choice_mode"), "error": res.get("error", ""),
                    "provider_note": res.get("provider_note", ""), "content": res.get("content"),
                    "request": {"messages": req["messages"], "tools": req["tools"]},
                    "response": res.get("raw"),
                }
                path.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
                stats[f"status_{record['status']}"] += 1
                if record["status"] == "error":
                    consecutive_errors += 1
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        aborted = f"stopped after {consecutive_errors} consecutive errors: {record['error'][:200]}"
                else:
                    consecutive_errors = 0
                time.sleep(args.delay)

    lines = [f"## Choice run `{args.study}` · `{model}` · T={args.temperature:g}", "",
             "| outcome | count |", "|---|---|", *[f"| {k} | {v} |" for k, v in sorted(stats.items())],
             "", "### Spend", *llm.spend_report(PRICES_PER_M)]
    if aborted:
        lines += ["", f"**ABORTED:** {aborted}"]
    summary = "\n".join(lines)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary + "\n")
    if aborted:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
