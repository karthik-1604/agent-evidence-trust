"""Run every selected vendor on every question; write one immutable artifact per trial.

    python -m aet.benchmark.run_vendors --run-label r1 --vendors tavily,exa,serper --limit 3 --max-calls 10

Resumable and idempotent: a (question, vendor, config, run_label) trial that already exists is
skipped, so a crashed or rate-limited run can simply be started again. --max-calls is a hard spend
cap per vendor per invocation.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .vendors import VENDORS, config_hash


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _age_hours(published_at: str, at: datetime) -> float:
    pub = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    return round((at - pub).total_seconds() / 3600, 3)


def load_questions(data: Path, statuses: set[str]) -> list[dict]:
    qs = []
    for p in sorted((data / "questions").glob("*.json")):
        q = json.loads(p.read_text(encoding="utf-8"))
        if q.get("review", {}).get("status", "pending") in statuses:
            qs.append(q)
    return qs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-label", required=True, help="e.g. r1 (first run), r2 (drift re-run)")
    ap.add_argument("--vendors", default=",".join(VENDORS))
    ap.add_argument("--statuses", default="pending,accepted,edited", help="review statuses to include")
    ap.add_argument("--batch", default="", help="only questions from this batch (optional)")
    ap.add_argument("--limit", type=int, default=0, help="max questions (0 = all)")
    ap.add_argument("--max-calls", type=int, required=True, help="hard cap on API calls per vendor")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between calls to one vendor")
    ap.add_argument("--data", default="data")
    args = ap.parse_args()

    data = Path(args.data)
    questions = load_questions(data, set(args.statuses.split(",")))
    if args.batch:
        questions = [q for q in questions if q.get("design", {}).get("batch") == args.batch]
    if args.limit:
        questions = questions[: args.limit]

    stats: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for vname in args.vendors.split(","):
        vendor = VENDORS[vname]()
        chash = config_hash(vendor)
        outdir = data / "trials" / args.run_label / vname
        outdir.mkdir(parents=True, exist_ok=True)
        calls = 0
        for q in questions:
            path = outdir / f"{q['question_id']}__{chash}.json"
            if path.exists():
                stats[vname]["skipped_existing"] += 1
                continue
            if calls >= args.max_calls:
                stats[vname]["not_run_cap"] += 1
                continue
            at = datetime.now(timezone.utc)
            out = vendor.search(q["question"])
            calls += 1
            trial = {
                "trial_id": f"{q['question_id']}__{vname}__{chash}__{args.run_label}",
                "question_id": q["question_id"],
                "vendor": vname,
                "config": vendor.config,
                "config_hash": chash,
                "run_label": args.run_label,
                "requested_at": _iso(at),
                "age_hours": _age_hours(q["source"]["published_at"], at),
                "status": out.status,
                "error": out.error,
                "latency_ms": out.latency_ms,
                "provider_cost": out.provider_cost,
                "est_cost_usd": out.est_cost_usd,
                "request": out.request,
                "results": out.results,
                "raw_sha256": out.raw_sha256,
                "raw": out.raw,
            }
            path.write_text(json.dumps(trial, indent=1, ensure_ascii=False), encoding="utf-8")
            s = stats[vname]
            s["calls"] += 1
            s[f"status_{out.status}"] += 1
            if out.est_cost_usd is not None:
                s["est_cost_usd"] += out.est_cost_usd
            if out.latency_ms is not None:
                s["latency_ms_sum"] += out.latency_ms
            time.sleep(args.delay)

    lines = [f"## Vendor run `{args.run_label}` · {len(questions)} questions",
             "", "| vendor | calls | ok | empty | errors | skipped (exists) | not run (cap) | mean latency | est. cost |",
             "|---|---|---|---|---|---|---|---|---|"]
    for v, s in stats.items():
        errs = s["status_error"] + s["status_timeout"] + s["status_rate_limited"]
        mean_lat = s["latency_ms_sum"] / s["calls"] if s["calls"] else 0
        lines.append(f"| {v} | {int(s['calls'])} | {int(s['status_ok'])} | {int(s['status_empty'])} | {int(errs)} "
                     f"| {int(s['skipped_existing'])} | {int(s['not_run_cap'])} | {mean_lat:.0f} ms | ${s['est_cost_usd']:.4f} |")
    summary = "\n".join(lines)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(summary + "\n")


if __name__ == "__main__":
    main()
