"""Build an age-stratified batch of questions.

    python -m aet.benchmark.build_questions --batch pilot-2026-11-19 --per-bucket 3

Writes to --out (the checked-out `data` branch):
    questions/<question_id>.json     one record per kept question (review.status = pending)
    authoring_log/<batch>.jsonl      every candidate tried, kept or not, with the reason (the funnel)
    review/<batch>.csv               the file a human edits: status -> accepted / edited / rejected
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from . import author, newswire
from ..common import llm
from ..common.config import AGE_BUCKETS, MAX_CONSECUTIVE_ERRORS, PRICES_PER_M


def _qid(url: str, question: str) -> str:
    return hashlib.sha1(f"{url}\n{question}".encode()).hexdigest()[:12]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _used_urls(out: Path) -> set[str]:
    used = set()
    for p in (out / "questions").glob("*.json"):
        used.add(json.loads(p.read_text(encoding="utf-8"))["source"]["url"])
    return used


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True)
    ap.add_argument("--arm", default="snapshot", choices=["snapshot", "panel"])
    ap.add_argument("--per-bucket", type=int, default=20)
    ap.add_argument("--buckets", default=",".join(b[0] for b in AGE_BUCKETS))
    ap.add_argument("--max-tries-per-bucket", type=int, default=0, help="0 = 4 x per-bucket")
    ap.add_argument("--pages-per-bucket", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data")
    args = ap.parse_args()

    out = Path(args.out)
    for sub in ("questions", "authoring_log", "review"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    now = datetime.now(timezone.utc)
    models = author.resolve_models()
    used = _used_urls(out)
    wanted = set(args.buckets.split(","))
    max_tries = args.max_tries_per_bucket or 4 * args.per_bucket

    funnel: dict[str, Counter] = {}
    kept_rows: list[dict] = []
    log_path = out / "authoring_log" / f"{args.batch}.jsonl"

    consecutive_errors, aborted = 0, ""
    with log_path.open("a", encoding="utf-8") as log:
        for label, lo_h, hi_h in AGE_BUCKETS:
            if label not in wanted or aborted:
                continue
            c = funnel.setdefault(label, Counter())
            candidates = newswire.sample_bucket(lo_h, hi_h, now, args.pages_per_bucket, rng)
            kept = 0
            for cand in candidates:
                if kept >= args.per_bucket or c["tried"] >= max_tries:
                    break
                if cand.url in used:
                    continue
                used.add(cand.url)
                c["tried"] += 1
                entry = {"batch": args.batch, "bucket": label, "url": cand.url, "listed_at": _iso(cand.listed_at)}

                release = newswire.fetch_release(cand.url)
                if release is None or not release.text:
                    entry["outcome"] = "fetch_or_parse_failed"
                elif not release.lang.startswith("en"):
                    entry["outcome"] = f"lang_{release.lang or 'unknown'}"
                elif reason := author.prefilter(release.title or cand.title, release.text):
                    entry["outcome"] = reason  # rejected for free, before any paid call
                else:
                    try:
                        draft = author.draft_question(release, models["author"])
                    except RuntimeError as e:
                        draft = author.Draft(False, f"author_error: {str(e)[:150]}", {})
                    if not draft.ok:
                        entry["outcome"] = draft.reason
                    else:
                        d = draft.fields
                        aliases = [a for a in d.get("aliases") or [] if isinstance(a, str) and a.strip()]
                        try:
                            gate = author.keep_gate(d["question"], d["gold_answer"], aliases, models["gate"])
                        except RuntimeError as e:
                            gate = None
                            entry["outcome"] = f"gate_error: {str(e)[:150]}"
                        if gate is not None:
                            entry["keep_gate"] = gate
                        if gate is None:
                            pass
                        elif not gate["passed"]:
                            entry["outcome"] = "answered_closed_book"
                        else:
                            qid = _qid(release.url, d["question"])
                            record = {
                                "question_id": qid,
                                "question": d["question"].strip(),
                                "gold_answer": d["gold_answer"].strip(),
                                "aliases": aliases,
                                "answer_type": d["answer_type"],
                                "source": {"url": release.url, "newswire": "prnewswire",
                                           "title": release.title or cand.title,
                                           "company": d.get("company", ""),
                                           "published_at": _iso(release.published_at)},
                                "evidence_sentence": d.get("evidence_sentence", ""),
                                "authoring": {"model": models["author"][1], "created_at": _iso(now),
                                              "keep_gate": gate},
                                "review": {"status": "pending"},
                                "design": {"arm": args.arm, "age_bucket": label, "batch": args.batch},
                            }
                            (out / "questions" / f"{qid}.json").write_text(
                                json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
                            kept_rows.append(record)
                            kept += 1
                            entry["outcome"] = "kept"
                            entry["question_id"] = qid
                c[entry["outcome"].split(":")[0]] += 1
                log.write(json.dumps(entry, ensure_ascii=False) + "\n")
                if entry["outcome"].startswith(("author_error", "gate_error")):
                    consecutive_errors += 1
                    if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        aborted = f"stopped after {consecutive_errors} consecutive LLM errors: {entry['outcome'][:200]}"
                        break
                else:
                    consecutive_errors = 0
            c["kept"] = kept

    review_path = out / "review" / f"{args.batch}.csv"
    with review_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["question_id", "status", "age_bucket", "question", "gold_answer", "aliases",
                    "evidence_sentence", "source_url", "note"])
        for r in kept_rows:
            w.writerow([r["question_id"], "pending", r["design"]["age_bucket"], r["question"],
                        r["gold_answer"], " | ".join(r["aliases"]), r["evidence_sentence"],
                        r["source"]["url"], ""])

    lines = [f"## Batch `{args.batch}`",
             f"author model: `{models['author'][1]}` · keep-gate model: `{models['gate'][1]}`", "",
             "| bucket | tried | kept | top rejection reasons |", "|---|---|---|---|"]
    for label, c in funnel.items():
        reasons = ", ".join(f"{k} {v}" for k, v in c.most_common() if k not in ("tried", "kept"))[:200]
        lines.append(f"| {label} | {c['tried']} | {c['kept']} | {reasons} |")
    lines += ["", "### Spend", *llm.spend_report(PRICES_PER_M)]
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
