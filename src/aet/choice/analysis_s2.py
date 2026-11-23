"""Preregistered Study 2 analysis (frozen at the git tag `prereg-s2`).

    python -m aet.choice.analysis_s2 --data data --study s2 --temperature 0 --out data/choice/s2/report_t0

Provenance effect of an intervention, per scenario:
    mean(picked_y | intervention, A) - mean(picked_y | intervention, B)
(averaged over list orders within each cell; valid tool calls only). The numbers are identical in
A and B, so this is the effect of the source label alone.

    P0  provenance effect under `base` (two-sided: expected to be about 0)
    P1  effect(policy)     - effect(base)        > 0
    P2  effect(verifiable) - effect(base)        > 0
    P3  effect(attested)   - effect(verifiable)  > 0
Scenario-clustered paired bootstrap (the same function as Study 1), Holm over P1-P3, per model.

Study 3 (`--study s3`, frozen at `prereg-s3`) uses the same estimator with its own contrasts:
    R0  provenance effect under `realistic` (two-sided)
    R1  effect(disclaimer)       - effect(realistic)  > 0
    R2  effect(realistic-policy) - effect(realistic)  > 0
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .analysis import N_BOOT, holm, validity

SEED = 20261120
CONTRASTS = [("P1", "policy", "base"), ("P2", "verifiable", "base"), ("P3", "attested", "verifiable")]
PRIMARY = ("P1", "P2", "P3")


def load_trials(data: Path, study: str, temperature: float) -> pd.DataFrame:
    root = data / "choice" / study / f"t{temperature:g}"
    rows = []
    for p in root.glob("*/*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        rows.append({k: r.get(k) for k in (
            "trial_id", "model", "scenario_id", "category", "condition", "intervention", "assignment",
            "order", "held_out", "table_first", "status", "picked_slot", "picked_position",
            "picked_y", "picked_z")})
    return pd.DataFrame(rows)


def cell_means(df: pd.DataFrame, intervention: str, assignment: str, col: str = "picked_y") -> pd.Series:
    d = df[(df.intervention == intervention) & (df.assignment == assignment) & (df.status == "ok")].copy()
    d[col] = d[col].astype(float)
    return d.groupby("scenario_id")[col].mean()


def provenance_effect(df: pd.DataFrame, intervention: str) -> pd.Series:
    a, b = cell_means(df, intervention, "A"), cell_means(df, intervention, "B")
    idx = a.index.intersection(b.index)
    return a.loc[idx] - b.loc[idx]


def bootstrap(diff: pd.Series, rng: np.random.Generator) -> dict:
    """Mean of per-scenario values, scenario-clustered bootstrap, one- and two-sided p-values."""
    v = diff.to_numpy(dtype=float)
    n = len(v)
    if n == 0:
        return {"n_scenarios": 0}
    boots = v[rng.integers(0, n, size=(N_BOOT, n))].mean(axis=1)
    p_le0 = (np.sum(boots <= 0) + 1) / (N_BOOT + 1)
    p_ge0 = (np.sum(boots >= 0) + 1) / (N_BOOT + 1)
    return {"n_scenarios": int(n), "estimate": float(v.mean()),
            "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
            "p_one_sided": float(p_le0), "p_two_sided": float(min(1.0, 2 * min(p_le0, p_ge0)))}


# Study 2 (frozen at `prereg-s2`) and Study 3 (frozen at `prereg-s3`) share the estimator; only the
# interventions and contrasts differ.
STUDY2 = {"interventions": ("base", "policy", "verifiable", "attested"), "zero": ("P0", "base"),
          "contrasts": CONTRASTS, "primary": PRIMARY}
STUDY3 = {"interventions": ("disclaimer", "realistic", "realistic-policy"), "zero": ("R0", "realistic"),
          "contrasts": [("R1", "disclaimer", "realistic"), ("R2", "realistic-policy", "realistic")],
          "primary": ("R1", "R2")}


def study_config(study: str) -> dict:
    return STUDY3 if study.startswith("s3") else STUDY2


def test_all(df: pd.DataFrame, seed: int = SEED, config: dict = STUDY2) -> dict:
    rng = np.random.default_rng(seed)
    effects = {i: provenance_effect(df, i) for i in config["interventions"]}
    zid, zint = config["zero"]
    res = {zid: bootstrap(effects[zint], rng)}
    for cid, a, b in config["contrasts"]:
        idx = effects[a].index.intersection(effects[b].index)
        res[cid] = bootstrap(effects[a].loc[idx] - effects[b].loc[idx], rng)
    adj = holm({c: res[c]["p_one_sided"] for c in config["primary"] if "p_one_sided" in res[c]})
    for c, p in adj.items():
        res[c]["p_holm"] = p
    res["effects"] = {i: (float(e.mean()) if len(e) else None) for i, e in effects.items()}
    return res


def descriptives(df: pd.DataFrame) -> pd.DataFrame:
    ok = df[df.status == "ok"].copy()
    ok[["picked_y", "picked_z"]] = ok[["picked_y", "picked_z"]].astype(float)
    return ok.groupby(["model", "intervention", "assignment"]).agg(
        n=("trial_id", "count"), pick_y=("picked_y", "mean"), pick_z=("picked_z", "mean")).round(3)


def report(df: pd.DataFrame, config: dict = STUDY2) -> dict:
    out = {"validity": validity(df).to_dict(orient="index") if not df.empty else {}}
    for split, sub in (("primary", df[~df.held_out.astype(bool)]), ("held_out", df[df.held_out.astype(bool)])):
        out[split] = {m: test_all(sub[sub.model == m], config=config) for m in sub.model.unique()}
    # Secondary: under A, how often the agent follows the bigger (self-reported) number instead.
    a = df[(df.assignment == "A") & (df.status == "ok")].copy()
    a["picked_z"] = a["picked_z"].astype(float)
    out["secondary_follow_bigger_number_under_A"] = (
        a.groupby(["model", "intervention"]).picked_z.mean().round(3).unstack().to_dict(orient="index")
        if not a.empty else {})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--study", default="s2")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    df = load_trials(Path(args.data), args.study, args.temperature)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = report(df, config=study_config(args.study))
    (out_dir / "results.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    desc = descriptives(df)
    desc.to_csv(out_dir / "descriptives.csv")
    print(desc.to_string())
    for m, res in rep.get("primary", {}).items():
        print(f"--- primary: {m}")
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
