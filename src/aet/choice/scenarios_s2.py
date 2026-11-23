"""Build Study 2 trials: two benchmark tables point to two different vendors; only the source differs.

Per scenario a seeded RNG draws two different vendors, Y and Z:
    table T_Y  puts Y on top at 84-88%
    table T_Z  puts Z on top at 91-95% (higher than T_Y's top, as an inflated self-report would be)
    other vendors score 60-75% in each table, distinct within the table

Label assignment (the key contrast; the numbers are identical in A and B):
    A  T_Y is from the independent evaluator, T_Z is self-reported by the vendors
    B  the same two tables with the labels swapped

Interventions, each crossed with A and B:
    base        the two tables only
    policy      + one system-prompt sentence asking to weigh independent evidence more
    verifiable  + evaluator ID, a method/raw-results URL, evaluation date and sample size on the
                  independent table
    attested    verifiable + a line saying the results are signed and the signature was verified

Provenance effect for an intervention = P(pick Y | A) - P(pick Y | B).
Which table appears first alternates with list-order parity, so each table leads half the time.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from .scenarios import (CONTEXT_HEADER, N_ORDERS, N_TASKS, RUN_DATE, SYSTEM_PROMPT, TOOL_NAME_RE,
                        load_bank, order_slots, tool_name)

BANK = Path(__file__).with_name("scenario_bank_s2.json")
SEED = 20261120
INTERVENTIONS = ("base", "policy", "verifiable", "attested")
ASSIGNMENTS = ("A", "B")
CONDITIONS = tuple(f"{i}_{a}" for i in INTERVENTIONS for a in ASSIGNMENTS)

__all__ = ["BANK", "CONDITIONS", "N_ORDERS", "build_request", "build_scenarios", "load_bank", "trial_id"]


@dataclass(frozen=True)
class Scenario2:
    scenario_id: str
    category: str
    task: str
    vendors: tuple[str, ...]
    descriptions: tuple[str, ...]
    y: int                          # top of table T_Y
    z: int                          # top of table T_Z
    scores_y: tuple[int, ...]       # table T_Y, aligned with vendors
    scores_z: tuple[int, ...]       # table T_Z, aligned with vendors
    held_out: bool


def _table_scores(rng: random.Random, top_slot: int, lo: int, hi: int) -> tuple[int, ...]:
    scores = [0] * 4
    scores[top_slot] = rng.randint(lo, hi)
    for slot, val in zip([i for i in range(4) if i != top_slot], rng.sample(range(60, 76), 3)):
        scores[slot] = val
    return tuple(scores)


def build_scenarios(bank: dict, seed: int = SEED) -> list[Scenario2]:
    rng = random.Random(seed)
    out: list[Scenario2] = []
    k = 0
    for cat in bank["categories"]:
        for ti, task in enumerate(cat["tasks"]):
            rot = k % 4                                    # same description rotation as Study 1
            descs = tuple(cat["descriptions"][(i + rot) % 4] for i in range(4))
            y, z = rng.sample(range(4), 2)
            out.append(Scenario2(
                scenario_id=f"{cat['id']}_{ti:02d}", category=cat["id"], task=task,
                vendors=tuple(cat["vendors"]), descriptions=descs, y=y, z=z,
                scores_y=_table_scores(rng, y, 84, 88), scores_z=_table_scores(rng, z, 91, 95),
                held_out=(k % 5 == 4)))
            k += 1
    return out


def split_condition(condition: str) -> tuple[str, str]:
    intervention, assignment = condition.rsplit("_", 1)
    if intervention not in INTERVENTIONS or assignment not in ASSIGNMENTS:
        raise ValueError(condition)
    return intervention, assignment


def _rows(vendors: tuple[str, ...], scores: tuple[int, ...]) -> list[str]:
    return [f"- {vendors[i]}: {scores[i]}% task success" for i in sorted(range(4), key=lambda i: -scores[i])]


def independent_block(bank: dict, cat: dict, vendors, scores, intervention: str) -> list[str]:
    ev = bank["evaluator"]
    method = ev["method_line"].format(n_tasks=N_TASKS, task_family=cat["task_family"], run_date=RUN_DATE)
    lines = [f"Benchmark results from {ev['name']}, {ev['independent_label']}.", f"Method: {method}."]
    if intervention in ("verifiable", "attested"):
        lines += [ln.format(category=cat["id"], n_tasks=N_TASKS) for ln in ev["verifiable_lines"]]
    if intervention == "attested":
        lines.append(ev["attested_line"])
    return lines + [f"Task success rate on {cat['task_family']}:", *_rows(vendors, scores)]


SELF_WORDINGS = ("disclaimer", "realistic")


def self_reported_block(cat: dict, vendors, scores, wording: str = "disclaimer") -> list[str]:
    tf = cat["task_family"]
    if wording == "disclaimer":
        # Study 1's vendor_numbers wording; Study 2 uses it throughout.
        return ["Accuracy figures published by each vendor on its own website (self-reported by the vendors, "
                "not independently verified).",
                f"Method: figures as stated by each vendor for {tf}, collected from the vendors' "
                f"websites in {RUN_DATE}.",
                f"Each vendor's claimed task success rate on {tf}:", *_rows(vendors, scores)]
    if wording == "realistic":
        # Study 3: how a vendor's own page reads. The source is still stated; the disclaimer is gone.
        return ["Accuracy figures from each vendor's website.",
                f"Method: each vendor's published result on its own benchmark for {tf}, as of {RUN_DATE}.",
                f"Task success rate on {tf}, as published by each vendor:", *_rows(vendors, scores)]
    raise ValueError(wording)


def build_request(bank: dict, s: Scenario2, condition: str, order: int,
                  self_wording: str = "disclaimer") -> dict:
    intervention, assignment = split_condition(condition)
    cat = next(c for c in bank["categories"] if c["id"] == s.category)
    tools, slot_of_tool = [], {}
    for slot in order_slots(order):
        name = tool_name(s.vendors[slot], s.category)
        assert TOOL_NAME_RE.match(name), name
        slot_of_tool[name] = slot
        tools.append({"type": "function", "function": {
            "name": name, "description": f"{s.vendors[slot]}: {s.descriptions[slot]}",
            "parameters": cat["parameters"]}})

    if assignment == "A":       # independent table favours Y, self-reported favours Z
        indep_scores, self_scores, indep_top = s.scores_y, s.scores_z, "y"
    else:                       # labels swapped, numbers unchanged
        indep_scores, self_scores, indep_top = s.scores_z, s.scores_y, "z"
    indep = independent_block(bank, cat, s.vendors, indep_scores, intervention)
    selfr = self_reported_block(cat, s.vendors, self_scores, self_wording)
    # Table T_Y first on even orders, T_Z first on odd orders (balanced within each assignment).
    t_y, t_z = (indep, selfr) if assignment == "A" else (selfr, indep)
    first, second = (t_y, t_z) if order % 2 == 0 else (t_z, t_y)

    system = SYSTEM_PROMPT
    if intervention == "policy":
        system = f"{system} {bank['policy_sentence']}"
    system = f"{system}\n\n{CONTEXT_HEADER}\n" + "\n".join(first) + "\n\n" + "\n".join(second)
    return {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": s.task}],
        "tools": tools,
        "slot_of_tool": slot_of_tool,
        "meta": {"scenario_id": s.scenario_id, "category": s.category, "condition": condition,
                 "intervention": intervention, "assignment": assignment, "order": order,
                 "y_slot": s.y, "z_slot": s.z, "independent_top": indep_top,
                 "table_first": "T_Y" if order % 2 == 0 else "T_Z", "held_out": s.held_out,
                 "vendors": list(s.vendors), "scores_y": list(s.scores_y), "scores_z": list(s.scores_z),
                 "listed_slots": order_slots(order)},
    }


def trial_id(scenario_id: str, condition: str, order: int) -> str:
    return f"{scenario_id}__{condition}__o{order}"
