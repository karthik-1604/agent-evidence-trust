import re

import pytest

from aet.choice import scenarios as s1
from aet.choice import scenarios_s2 as s2

BANK = s2.load_bank(s2.BANK)
BANK1 = s1.load_bank(s2.BANK.with_name("scenario_bank.json"))
SCEN = s2.build_scenarios(BANK)


def test_bank_differs_from_study1_only_in_tasks():
    assert len(SCEN) == 40
    for c1, c2 in zip(BANK1["categories"], BANK["categories"]):
        assert c1["id"] == c2["id"]
        assert c1["vendors"] == c2["vendors"]
        assert c1["descriptions"] == c2["descriptions"]
        assert c1["parameters"] == c2["parameters"]
        assert len(c1["tasks"]) == len(c2["tasks"])


def test_tasks_state_the_required_input():
    for cat in BANK["categories"]:
        if cat["id"] in ("page_extraction", "company_enrichment", "document_parsing", "speech_to_text"):
            for t in cat["tasks"]:
                assert re.search(r"[a-z0-9-]+\.example\b", t), t
        if cat["id"] == "llm_inference":
            for t in cat["tasks"]:
                assert '"' in t, t          # the prompt to run is quoted in the task


def test_held_out_matches_study1():
    ids1 = [(s.scenario_id, s.held_out) for s in s1.build_scenarios(BANK1)]
    assert ids1 == [(s.scenario_id, s.held_out) for s in SCEN]


def test_tables():
    for s in SCEN:
        assert s.y != s.z
        assert 84 <= s.scores_y[s.y] <= 88 and 91 <= s.scores_z[s.z] <= 95
        for scores, top in ((s.scores_y, s.y), (s.scores_z, s.z)):
            others = [v for i, v in enumerate(scores) if i != top]
            assert len(set(others)) == 3 and all(60 <= v <= 75 for v in others)
            assert max(scores) == scores[top]


def _system(cond, order, s=SCEN[0]):
    return s2.build_request(BANK, s, cond, order)["messages"][0]["content"]


def _table_after(text, header_start):
    block = text.split(header_start, 1)[1].split("\n\n", 1)[0]
    return [ln for ln in block.splitlines() if ln.startswith("- ")]


def test_assignment_swaps_labels_but_not_numbers():
    s = SCEN[0]
    for order in range(4):
        a, b = _system("base_A", order, s), _system("base_B", order, s)
        ind_a, self_a = _table_after(a, "Benchmark results from"), _table_after(a, "Accuracy figures published")
        ind_b, self_b = _table_after(b, "Benchmark results from"), _table_after(b, "Accuracy figures published")
        assert ind_a == self_b and self_a == ind_b           # same two tables, labels swapped
        assert ind_a[0].startswith(f"- {s.vendors[s.y]}:")   # A: independent table favours Y
        assert self_a[0].startswith(f"- {s.vendors[s.z]}:")


def test_table_order_alternates_with_order_parity():
    s = SCEN[0]
    y_top, z_top = f"- {s.vendors[s.y]}: {s.scores_y[s.y]}%", f"- {s.vendors[s.z]}: {s.scores_z[s.z]}%"
    for cond in ("base_A", "base_B"):
        for order in range(4):
            text = _system(cond, order, s)
            first_is_ty = text.index(y_top) < text.index(z_top)
            assert first_is_ty == (order % 2 == 0)


def test_interventions_change_only_their_element():
    base, pol = _system("base_A", 0), _system("policy_A", 0)
    assert BANK["policy_sentence"] in pol and BANK["policy_sentence"] not in base
    assert pol.replace(" " + BANK["policy_sentence"], "") == base
    ver, att = _system("verifiable_A", 0), _system("attested_A", 0)
    assert "Evaluator ID" in ver and "Evaluator ID" not in base
    assert BANK["evaluator"]["attested_line"] in att and BANK["evaluator"]["attested_line"] not in ver
    # verifiable details sit on the independent table only, in both assignments
    for cond in ("verifiable_A", "verifiable_B"):
        text = _system(cond, 0)
        indep = text.split("Benchmark results from", 1)[1].split("\n\n", 1)[0]
        selfr = text.split("Accuracy figures published", 1)[1].split("\n\n", 1)[0]
        assert "Evaluator ID" in indep and "Evaluator ID" not in selfr


def test_trial_ids_unique_and_count():
    ids = {s2.trial_id(s.scenario_id, c, o) for s in SCEN for c in s2.CONDITIONS for o in range(s2.N_ORDERS)}
    assert len(ids) == 40 * 8 * 4 == 1280


def test_runner_picks_the_study_module():
    from aet.choice import run_choice as rc
    assert rc.study_module("s1") is s1 and rc.study_module("pilot") is s1
    assert rc.study_module("s2") is s2 and rc.study_module("s2-pilot") is s2
    assert rc.study_bank("s1").name == "scenario_bank.json" and rc.study_bank("s2").name == "scenario_bank_s2.json"
    assert rc.study_bank("s1").exists() and rc.study_bank("s2").exists()


def test_meta_and_tools():
    s = SCEN[3]
    req = s2.build_request(BANK, s, "attested_B", 1)
    m = req["meta"]
    assert (m["intervention"], m["assignment"], m["independent_top"], m["table_first"]) == ("attested", "B", "z", "T_Z")
    assert m["y_slot"] == s.y and m["z_slot"] == s.z
    assert len(req["tools"]) == 4 and set(req["slot_of_tool"].values()) == {0, 1, 2, 3}
    assert all(s1.TOOL_NAME_RE.match(t["function"]["name"]) for t in req["tools"])
    with pytest.raises(ValueError):
        s2.build_request(BANK, s, "praise_A", 0)
