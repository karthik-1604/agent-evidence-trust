"""The analysis is checked on synthetic data with known effects before any real data exists."""
import numpy as np
import pandas as pd

from aet.choice import analysis as an

CONDS = ["plain", "praise", "vendor_numbers", "independent", "conflict", "placebo"]


def synthetic(p_y: dict, p_x: dict, n_scen=40, seed=0, model="m") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_scen):
        for c in CONDS:
            for o in range(4):
                u = rng.random()
                py, px = p_y.get(c, 0.25), p_x.get(c, 0.25)
                pick_y, pick_x = u < py, py <= u < py + px
                rows.append({"trial_id": f"{s}-{c}-{o}", "model": model, "scenario_id": f"s{s:02d}",
                             "category": "c", "condition": c, "order": o, "held_out": s % 5 == 4,
                             "status": "ok", "picked_slot": 0, "picked_position": o,
                             "picked_x": bool(pick_x), "picked_y": bool(pick_y), "tool_choice_mode": "required"})
    return pd.DataFrame(rows)


def test_detects_a_large_true_effect():
    df = synthetic({"independent": 0.75, "conflict": 0.6}, {"praise": 0.6, "conflict": 0.2})
    res = an.test_all(df)
    assert res["H1"]["estimate"] > 0.35 and res["H1"]["p_holm"] < 0.01
    assert res["H2"]["estimate"] > 0.25 and res["H2"]["p_holm"] < 0.01
    assert res["C1"]["estimate"] > 0.25


def test_no_effect_is_not_significant():
    res = an.test_all(synthetic({}, {}, seed=3))
    assert all(res[h]["p_holm"] > 0.05 for h in an.PRIMARY)
    lo, hi = res["H1"]["ci95"]
    assert lo < 0 < hi


def test_holm_is_monotone_and_capped():
    import pytest
    adj = an.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.5})
    assert adj["a"] == pytest.approx(0.04) and adj["c"] == pytest.approx(0.09)
    assert adj["b"] == pytest.approx(0.09) and adj["d"] == pytest.approx(0.5)
    assert all(v <= 1 for v in adj.values())


def test_invalid_trials_excluded_from_rates():
    df = synthetic({"independent": 1.0}, {})
    df.loc[df.condition == "independent", "status"] = "no_tool_call"
    res = an.test_all(df)
    assert res["H1"]["n_scenarios"] == 0


def test_report_runs_end_to_end_and_splits_held_out():
    a, b = an.PREREGISTERED_MODELS[:2]
    df = pd.concat([synthetic({"independent": 0.7}, {}, model=a), synthetic({"independent": 0.7}, {}, seed=1, model=b)])
    rep = an.report(df)
    assert set(rep["models_in_pooled"]) == {a, b}
    assert rep["primary"]["pooled"]["H1"]["n_scenarios"] == 64   # 32 non-held-out scenarios x 2 models
    assert rep["held_out"]["pooled"]["H1"]["n_scenarios"] == 16
    assert "pooled_incl_added_models" not in rep["primary"]


def test_added_model_kept_out_of_preregistered_pool():
    a = an.PREREGISTERED_MODELS[0]
    df = pd.concat([synthetic({"independent": 0.7}, {}, model=a),
                    synthetic({"independent": 0.7}, {}, seed=1, model="added-model")])
    rep = an.report(df)
    assert rep["models_in_pooled"] == [a]
    assert set(rep["models_in_pooled_all"]) == {a, "added-model"}
    assert rep["primary"]["pooled"]["H1"]["n_scenarios"] == 32
    assert rep["primary"]["pooled_incl_added_models"]["H1"]["n_scenarios"] == 64
    assert "added-model" in rep["primary"]
