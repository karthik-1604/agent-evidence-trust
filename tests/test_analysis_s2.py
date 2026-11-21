import numpy as np
import pandas as pd

from aet.choice import analysis_s2 as an

INTERVENTIONS = ("base", "policy", "verifiable", "attested")


def synthetic(p_y: dict, n_scen=40, seed=0, model="m") -> pd.DataFrame:
    """p_y[(intervention, assignment)] = probability of picking Y; otherwise Z is picked."""
    rng = np.random.default_rng(seed)
    rows = []
    for s in range(n_scen):
        for i in INTERVENTIONS:
            for a in ("A", "B"):
                for o in range(4):
                    y = bool(rng.random() < p_y.get((i, a), 0.0))
                    rows.append({"trial_id": f"s{s}_{i}_{a}_{o}", "model": model, "scenario_id": f"s{s:02d}",
                                 "category": "c", "condition": f"{i}_{a}", "intervention": i, "assignment": a,
                                 "order": o, "held_out": s % 5 == 4, "status": "ok",
                                 "picked_y": y, "picked_z": not y})
    return pd.DataFrame(rows)


def test_number_follower_has_no_provenance_effect():
    df = synthetic({})                                   # always picks Z (the bigger number)
    res = an.test_all(df)
    assert res["P0"]["estimate"] == 0 and res["P0"]["p_two_sided"] > 0.5
    for c in ("P1", "P2", "P3"):
        assert res[c]["estimate"] == 0 and res[c]["p_holm"] > 0.5


def test_planted_policy_effect_is_detected_and_others_are_not():
    df = synthetic({("policy", "A"): 0.8})               # only the policy sentence makes the label count
    res = an.test_all(df)
    assert res["P1"]["estimate"] > 0.6 and res["P1"]["p_holm"] < 0.01
    assert res["P2"]["estimate"] == 0 and res["P3"]["estimate"] == 0
    assert abs(res["effects"]["policy"] - 0.8) < 0.1


def test_attested_vs_verifiable_contrast():
    df = synthetic({("verifiable", "A"): 0.5, ("attested", "A"): 0.9})
    res = an.test_all(df)
    assert res["P2"]["estimate"] > 0.3 and res["P2"]["p_holm"] < 0.01
    assert res["P3"]["estimate"] > 0.2 and res["P3"]["p_holm"] < 0.05


def test_invalid_trials_are_excluded():
    df = synthetic({("policy", "A"): 1.0})
    df.loc[df.intervention == "policy", "status"] = "no_tool_call"
    res = an.test_all(df)
    assert res["P1"]["n_scenarios"] == 0


def test_report_splits_held_out_and_reports_secondary():
    df = synthetic({("base", "A"): 0.25}, model="gemini-4-argon")
    rep = an.report(df)
    assert rep["primary"]["gemini-4-argon"]["P0"]["n_scenarios"] == 32
    assert rep["held_out"]["gemini-4-argon"]["P0"]["n_scenarios"] == 8
    follow = rep["secondary_follow_bigger_number_under_A"]["gemini-4-argon"]
    assert abs(follow["base"] - 0.75) < 0.1 and follow["policy"] == 1.0
