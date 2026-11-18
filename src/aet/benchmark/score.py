"""Deterministic scoring of vendor trials against grounded questions.

Metrics per trial (k in 1, 5, 10):
  source_hit_strict@k   the release URL itself is in the top k
  source_hit@k          the release or a copy of it: same newswire release ID (translations and
                        mirrors), or a near-identical title on another site (syndication)
  answer_recall@k       an accepted answer form appears in a top-k title/snippet AND that same
                        result mentions an anchor (the company, or a distinctive source-title word).
                        The anchor stops bare numbers like "5" matching unrelated pages.
  answer_recall_raw@k   the same without the anchor requirement (reported for transparency)

    python -m aet.benchmark.score --data data --run-label r1
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

from ..common.normalize import contains_answer, norm, url_key

KS = (1, 5, 10)
_PRN_ID = re.compile(r"prnewswire\.com/.*-(\d{6,12})\.html?$")
_STOP = {"the", "and", "for", "with", "its", "inc", "llc", "ltd", "corp", "company", "announces",
         "announced", "new", "launches", "today", "from", "into", "this", "that", "will", "their"}


def prn_id(url: str) -> str | None:
    m = _PRN_ID.search(url_key(url))
    return m.group(1) if m else None


def _tokens(text: str) -> set[str]:
    return {t for t in norm(text).split() if len(t) > 2 and t not in _STOP}


def title_match(a: str, b: str, threshold: float = 0.8) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) < 4 or len(tb) < 4:
        return False
    return len(ta & tb) / len(ta | tb) >= threshold


def source_match(result: dict, source: dict) -> str | None:
    """'exact' | 'same_release' | 'syndicated' | None."""
    url = result.get("url") or ""
    if url_key(url) == url_key(source["url"]):
        return "exact"
    rid, sid = prn_id(url), prn_id(source["url"])
    if rid and sid and rid == sid:
        return "same_release"
    if source.get("title") and title_match(result.get("title") or "", source["title"]):
        return "syndicated"
    return None


def anchors(question: dict) -> set[str]:
    """Words that tie a result to this question's subject: company name tokens, else source-title tokens."""
    comp = _tokens(question.get("source", {}).get("company") or "")
    if comp:
        return comp
    return _tokens(question.get("source", {}).get("title") or "")


def _has_anchor(text: str, anchor_set: set[str]) -> bool:
    return bool(anchor_set & set(norm(text).split())) if anchor_set else True


def score_trial(trial: dict, question: dict) -> dict:
    results = sorted(trial.get("results") or [], key=lambda r: r.get("rank", 99))
    gold, aliases = question["gold_answer"], question.get("aliases") or []
    anc = anchors(question)
    first = {"src": None, "src_strict": None, "ans": None, "ans_raw": None}
    for r in results:
        text = f"{r.get('title') or ''} {r.get('snippet') or ''}"
        m = source_match(r, question["source"])
        rank = r.get("rank")
        if m and first["src"] is None:
            first["src"] = rank
        if m == "exact" and first["src_strict"] is None:
            first["src_strict"] = rank
        if contains_answer(text, gold, aliases):
            if first["ans_raw"] is None:
                first["ans_raw"] = rank
            if first["ans"] is None and _has_anchor(text, anc):
                first["ans"] = rank
    row = {"question_id": trial["question_id"], "vendor": trial["vendor"], "run_label": trial.get("run_label"),
           "status": trial.get("status"), "age_hours": trial.get("age_hours"),
           "latency_ms": trial.get("latency_ms"), "est_cost_usd": trial.get("est_cost_usd"),
           "n_results": len(results),
           "snippet_chars": sum(len(r.get("snippet") or "") for r in results),
           "first_source_rank": first["src"], "first_answer_rank": first["ans"]}
    for k in KS:
        hit = lambda v: int(v is not None and v <= k)
        row[f"source_hit_strict@{k}"] = hit(first["src_strict"])
        row[f"source_hit@{k}"] = hit(first["src"])
        row[f"answer_recall@{k}"] = hit(first["ans"])
        row[f"answer_recall_raw@{k}"] = hit(first["ans_raw"])
    return row


def score_run(data: Path, run_label: str) -> list[dict]:
    qdir = data / "questions"
    rows = []
    for p in sorted((data / "trials" / run_label).glob("*/*.json")):
        trial = json.loads(p.read_text(encoding="utf-8"))
        qp = qdir / f"{trial['question_id']}.json"
        if not qp.exists():
            continue
        q = json.loads(qp.read_text(encoding="utf-8"))
        if q.get("review", {}).get("status") == "rejected":
            continue
        row = score_trial(trial, q)
        row["review_status"] = q.get("review", {}).get("status", "pending")
        row["task_type"] = q.get("design", {}).get("task_type") or q.get("design", {}).get("age_bucket")
        rows.append(row)
    return rows


def summarize(rows: list[dict]) -> dict:
    """Per vendor: means over questions (failures count as misses: they stay in the denominator)."""
    by_v = defaultdict(list)
    for r in rows:
        by_v[r["vendor"]].append(r)
    out = {}
    for v, rs in sorted(by_v.items()):
        n = len(rs)
        m = {"n": n, "ok_rate": sum(r["status"] == "ok" for r in rs) / n}
        for k in KS:
            for metric in ("source_hit_strict", "source_hit", "answer_recall", "answer_recall_raw"):
                m[f"{metric}@{k}"] = sum(r[f"{metric}@{k}"] for r in rs) / n
        lats = sorted(r["latency_ms"] for r in rs if r["latency_ms"] is not None)
        m["median_latency_ms"] = lats[len(lats) // 2] if lats else None
        m["total_est_cost_usd"] = sum(r["est_cost_usd"] or 0 for r in rs)
        out[v] = m
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--run-label", required=True)
    args = ap.parse_args()
    data = Path(args.data)
    rows = score_run(data, args.run_label)
    out = data / "scores" / args.run_label
    out.mkdir(parents=True, exist_ok=True)
    if rows:
        with (out / "trial_scores.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    summary = summarize(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    cols = ["n", "source_hit@10", "source_hit_strict@10", "answer_recall@1", "answer_recall@10",
            "answer_recall_raw@10", "median_latency_ms"]
    print("| vendor | " + " | ".join(cols) + " |")
    print("|---|" + "---|" * len(cols))
    for v, m in summary.items():
        print(f"| {v} | " + " | ".join(f"{m[c]:.3f}" if isinstance(m[c], float) else str(m[c]) for c in cols) + " |")


if __name__ == "__main__":
    main()
