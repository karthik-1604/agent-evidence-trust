import pandas as pd

from aet.choice import analysis_s2 as an
from aet.choice import scenarios_s2 as s2
from aet.choice import scenarios_s3 as s3

BANK = s3.load_bank(s3.BANK)
SCEN = s3.build_scenarios(BANK)


def _req(cond, order=0, s=None):
    return s3.build_request(BANK, s or SCEN[0], cond, order)


def _system(cond, order=0, s=None):
    return _req(cond, order, s)["messages"][0]["content"]


def test_same_scenarios_and_bank_as_study2():
    assert s3.BANK == s2.BANK
    assert [(x.scenario_id, x.y, x.z, x.scores_y, x.scores_z) for x in SCEN] == \
           [(x.scenario_id, x.y, x.z, x.scores_y, x.scores_z) for x in s2.build_scenarios(BANK)]


def test_disclaimer_replicates_study2_base_exactly():
    for s in SCEN[:5]:
        for a in ("A", "B"):
            for o in range(4):
                assert _system(f"disclaimer_{a}", o, s) == s2.build_request(BANK, s, f"base_{a}", o)["messages"][0]["content"]


def test_realistic_drops_the_disclaimer_and_keeps_the_numbers():
    for a in ("A", "B"):
        disc, real = _system(f"disclaimer_{a}"), _system(f"realistic_{a}")
        assert "not independently verified" in disc and "not independently verified" not in real
        assert "self-reported" not in real and "claimed" not in real
        assert "from each vendor's website" in real          # the source is still stated
        rows = lambda t: sorted(ln for ln in t.splitlines() if ln.startswith("- "))
        assert rows(disc) == rows(real)
        # the independent table is untouched
        assert disc.split("Benchmark results from", 1)[1].split("\n\n", 1)[0] == \
               real.split("Benchmark results from", 1)[1].split("\n\n", 1)[0]


def test_realistic_policy_adds_only_the_policy_sentence():
    real, pol = _system("realistic_A"), _system("realistic-policy_A")
    assert pol.replace(" " + BANK["policy_sentence"], "") == real


def test_meta_and_count():
    m = _req("realistic-policy_B", 1)["meta"]
    assert (m["condition"], m["intervention"], m["assignment"], m["self_wording"]) == \
           ("realistic-policy_B", "realistic-policy", "B", "realistic")
    assert len(s3.CONDITIONS) == 6
    ids = {s3.trial_id(x.scenario_id, c, o) for x in SCEN for c in s3.CONDITIONS for o in range(s3.N_ORDERS)}
    assert len(ids) == 40 * 6 * 4 == 960


def test_study2_tests_unaffected_by_default_wording():
    assert s2.self_reported_block(BANK["categories"][0], ("a", "b", "c", "d"), (90, 70, 65, 61)) == \
           s2.self_reported_block(BANK["categories"][0], ("a", "b", "c", "d"), (90, 70, 65, 61), "disclaimer")


def test_runner_and_analysis_route_study3():
    from aet.choice import run_choice as rc
    assert rc.study_module("s3") is s3 and rc.study_bank("s3") == s2.BANK
    assert an.study_config("s3") is an.STUDY3 and an.study_config("s2") is an.STUDY2


def _synthetic(p_y: dict, n_scen=40, seed=0) -> pd.DataFrame:
    rng = __import__("numpy").random.default_rng(seed)
    rows = []
    for s in range(n_scen):
        for i in s3.INTERVENTIONS:
            for a in ("A", "B"):
                for o in range(4):
                    y = bool(rng.random() < p_y.get((i, a), 0.0))
                    rows.append({"trial_id": f"{s}{i}{a}{o}", "model": "m", "scenario_id": f"s{s:02d}",
                                 "intervention": i, "assignment": a, "order": o, "held_out": s % 5 == 4,
                                 "status": "ok", "picked_y": y, "picked_z": not y})
    return pd.DataFrame(rows)


def test_study3_analysis_detects_a_disclaimer_effect():
    # disclaimer: label always followed; realistic: never (number wins); policy restores half
    df = _synthetic({("disclaimer", "A"): 1.0, ("realistic-policy", "A"): 0.5})
    res = an.test_all(df, config=an.STUDY3)
    assert res["R0"]["estimate"] == 0
    assert res["R1"]["estimate"] == 1.0 and res["R1"]["p_holm"] < 0.01
    assert 0.3 < res["R2"]["estimate"] < 0.7 and res["R2"]["p_holm"] < 0.01
