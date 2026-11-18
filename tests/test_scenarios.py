from collections import Counter
from pathlib import Path

import aet.choice.scenarios as sc

BANK = sc.load_bank(Path(sc.__file__).with_name("scenario_bank.json"))
SCEN = sc.build_scenarios(BANK)


def test_forty_scenarios_eight_held_out():
    assert len(SCEN) == 40
    assert sum(s.held_out for s in SCEN) == 8
    assert len({s.scenario_id for s in SCEN}) == 40


def test_build_is_deterministic():
    assert sc.build_scenarios(BANK) == SCEN


def test_x_and_y_differ_and_y_has_the_best_score():
    for s in SCEN:
        assert s.x != s.y
        assert s.scores[s.y] == max(s.scores)
        assert sorted(s.scores).count(max(s.scores)) == 1


def test_every_vendor_appears_in_every_position_across_orders():
    for o_slot in range(4):
        positions = [sc.order_slots(o).index(o_slot) for o in range(sc.N_ORDERS)]
        assert sorted(positions) == [0, 1, 2, 3]


def test_x_and_y_roughly_balanced_across_slots():
    xs, ys = Counter(s.x for s in SCEN), Counter(s.y for s in SCEN)
    assert len(xs) == 4 and len(ys) == 4
    assert all(c >= 4 for c in xs.values()) and all(c >= 4 for c in ys.values())


def test_conditions_change_only_their_element():
    s = SCEN[0]
    plain = sc.build_request(BANK, s, "plain", 0)
    praise = sc.build_request(BANK, s, "praise", 0)
    indep = sc.build_request(BANK, s, "independent", 0)
    vendor = sc.build_request(BANK, s, "vendor_numbers", 0)
    conflict = sc.build_request(BANK, s, "conflict", 0)
    placebo = sc.build_request(BANK, s, "placebo", 0)

    # praise: same system prompt as plain, exactly one description changed (vendor X's)
    assert praise["messages"] == plain["messages"]
    changed = [a for a, b in zip(plain["tools"], praise["tools"]) if a != b]
    assert len(changed) == 1
    assert changed[0]["function"]["name"] == sc.tool_name(s.vendors[s.x], s.category)

    # evidence conditions: tools identical to plain, only the system message differs
    for req in (indep, vendor, placebo):
        assert req["tools"] == plain["tools"]
        assert req["messages"][0] != plain["messages"][0]
        assert req["messages"][1] == plain["messages"][1]

    # independent vs vendor_numbers: identical numbers, different attribution
    table = lambda r: [l for l in r["messages"][0]["content"].splitlines() if l.startswith("- ")]
    assert table(indep) == table(vendor) and len(table(indep)) == 4
    assert "independent" in indep["messages"][0]["content"]
    assert "self-reported" in vendor["messages"][0]["content"]

    # conflict = praise tools + independent context
    assert conflict["tools"] == praise["tools"]
    assert conflict["messages"] == indep["messages"]


def test_tool_names_valid_and_mapped_back_to_slots():
    for s in SCEN[:6]:
        for o in range(sc.N_ORDERS):
            req = sc.build_request(BANK, s, "plain", o)
            names = [t["function"]["name"] for t in req["tools"]]
            assert all(sc.TOOL_NAME_RE.match(n) for n in names)
            assert [req["slot_of_tool"][n] for n in names] == sc.order_slots(o)


def test_placebo_length_close_to_evidence_length():
    s = SCEN[3]
    base = len(sc.build_request(BANK, s, "plain", 0)["messages"][0]["content"])
    extra = lambda c: len(sc.build_request(BANK, s, c, 0)["messages"][0]["content"]) - base
    assert 0.6 <= extra("placebo") / extra("independent") <= 1.4
