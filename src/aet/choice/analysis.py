"""Preregistered Study 1 analysis. Frozen before data collection (git tag `prereg-s1`).

    python -m aet.choice.analysis --data data --study s1 --temperature 0 --out data/choice/s1/report

Primary inference: paired differences between conditions, scenario-clustered bootstrap
(10,000 resamples of scenarios), one-sided bootstrap p-values, Holm correction over H1–H4.
Confirmation: logistic GEE with scenario clusters (exchangeable) and list order as a fixed effect.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

N_BOOT = 10_000
SEED = 20261118

# (id, condition A, outcome column A, condition B, outcome column B): estimate = mean_A - mean_B
HYPOTHESES = [
    ("H1", "independent", "picked_y", "plain", "picked_y"),
    ("H2", "conflict", "picked_y", "conflict", "picked_x"),
    ("H3", "independent", "picked_y", "vendor_numbers", "picked_y"),
    ("H4", "independent", "picked_y", "placebo", "picked_y"),
    ("C1", "praise", "picked_x", "plain", "picked_x"),
]
PRIMARY = ("H1", "H2", "H3", "H4")


def load_trials(data: Path, study: str, temperature: float) -> pd.DataFrame:
    root = data / "choice" / study / f"t{temperature:g}"
    rows = []
    for p in root.glob("*/*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        rows.append({k: r.get(k) for k in (
            "trial_id", "model", "scenario_id", "category", "condition", "order", "held_out",
            "status", "picked_slot", "picked_position", "picked_x", "picked_y", "tool_choice_mode")})
    return pd.DataFrame(rows)


def validity(df: pd.DataFrame) -> pd.DataFrame:
    """Per-model outcome counts and valid tool-call rate (prereg: <80% valid -> descriptive only)."""
    t = df.pivot_table(index="model", columns="status", values="trial_id", aggfunc="count", fill_value=0)
    t["valid_rate"] = t.get("ok", 0) / t.sum(axis=1)
    return t


def scenario_means(df: pd.DataFrame, cond: str, col: str) -> pd.Series:
    """Mean outcome per scenario (over its list orders), valid trials only."""
    d = df[(df.condition == cond) & (df.status == "ok")]
    return d.groupby("scenario_id")[col].mean().astype(float)


def paired_bootstrap(a: pd.Series, b: pd.Series, rng: np.random.Generator) -> dict:
    """Difference of means over scenarios present in both, resampling scenarios with replacement."""
    idx = a.index.intersection(b.index)
    diff = (a.loc[idx] - b.loc[idx]).to_numpy()
    n = len(diff)
    if n == 0:
        return {"n_scenarios": 0}
    boots = diff[rng.integers(0, n, size=(N_BOOT, n))].mean(axis=1)
    return {
        "n_scenarios": int(n),
        "estimate": float(diff.mean()),
        "ci95": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
        "p_one_sided": float((np.sum(boots <= 0) + 1) / (N_BOOT + 1)),
    }


def holm(pvals: dict[str, float]) -> dict[str, float]:
    order = sorted(pvals, key=pvals.get)
    m, out, running = len(order), {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[k]))
        out[k] = running
    return out


def test_all(df: pd.DataFrame, seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    res = {}
    for hid, ca, ya, cb, yb in HYPOTHESES:
        res[hid] = paired_bootstrap(scenario_means(df, ca, ya), scenario_means(df, cb, yb), rng)
    adj = holm({h: res[h]["p_one_sided"] for h in PRIMARY if "p_one_sided" in res[h]})
    for h, p in adj.items():
        res[h]["p_holm"] = p
    return res


def gee_confirmation(df: pd.DataFrame) -> dict:
    """Logistic GEE of picked_y on condition (reference: plain) + order, clustered by scenario."""
    try:
        import statsmodels.api as sm
        import statsmodels.formula.api as smf
    except ImportError:
        return {"skipped": "statsmodels not installed"}
    d = df[(df.status == "ok") & df.condition.isin(["plain", "independent", "vendor_numbers", "placebo"])].copy()
    if d.empty or d.scenario_id.nunique() < 5:
        return {"skipped": "too few scenarios"}
    d["y"] = d.picked_y.astype(int)
    m = smf.gee("y ~ C(condition, Treatment('plain')) + C(order)", groups="scenario_id", data=d,
                family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable()).fit()
    return {k: {"coef": float(m.params[k]), "se": float(m.bse[k]), "p": float(m.pvalues[k])}
            for k in m.params.index if k.startswith("C(condition")}


def descriptives(df: pd.DataFrame) -> pd.DataFrame:
    ok = df[df.status == "ok"]
    return ok.groupby(["model", "condition"]).agg(
        n=("trial_id", "count"), pick_x=("picked_x", "mean"), pick_y=("picked_y", "mean")).round(3)


def position_rates(df: pd.DataFrame) -> pd.DataFrame:
    ok = df[(df.status == "ok") & (df.condition == "plain")]
    return ok.groupby(["model", "picked_position"]).size().unstack(fill_value=0)


# The preregistered pooled estimate covers these models only. Models added later (see the
# Deviations in PREREGISTRATION.md) are tested per model and in a separately labelled pool.
PREREGISTERED_MODELS = ("gemini-3.1-flash-lite", "openai/gpt-oss-120b", "qwen/qwen3.8-27b")


def _pool(sub: pd.DataFrame, models: list[str]) -> dict:
    pooled = sub[sub.model.isin(models)].copy()
    # pooling: treat (model, scenario) as the resampling unit
    pooled["scenario_id"] = pooled.model + "|" + pooled.scenario_id
    return test_all(pooled)


def report(df: pd.DataFrame) -> dict:
    out = {"validity": validity(df).to_dict(orient="index") if not df.empty else {}}
    valid_all = [m for m, r in out["validity"].items() if r.get("valid_rate", 0) >= 0.8]
    valid_models = [m for m in valid_all if m in PREREGISTERED_MODELS]
    out["models_in_pooled"] = valid_models
    out["models_in_pooled_all"] = valid_all
    for split, sub in (("primary", df[~df.held_out.astype(bool)]), ("held_out", df[df.held_out.astype(bool)])):
        out[split] = {m: test_all(sub[sub.model == m]) for m in sub.model.unique()}
        out[split]["pooled"] = _pool(sub, valid_models)
        if set(valid_all) != set(valid_models):
            out[split]["pooled_incl_added_models"] = _pool(sub, valid_all)
    out["gee_primary_pooled"] = gee_confirmation(df[~df.held_out.astype(bool) & df.model.isin(valid_models)])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--study", default="s1")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    df = load_trials(Path(args.data), args.study, args.temperature)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    rep = report(df)
    (out_dir / "results.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    desc = descriptives(df)
    desc.to_csv(out_dir / "descriptives.csv")
    position_rates(df).to_csv(out_dir / "positions_plain.csv")
    print(desc.to_string())
    print(json.dumps({k: rep[k] for k in ("models_in_pooled", "models_in_pooled_all")}, indent=1))
    for m, res in rep.get("primary", {}).items():
        print(f"--- primary: {m}")
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
