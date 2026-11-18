"""Build Study 1 trials from the scenario bank.

One scenario = one user task + four fictional vendors in one tool category. Each scenario is shown
under six conditions and in four list orders (cyclic rotations, so every vendor appears in every
position exactly once). Conditions differ in exactly one element:

    plain           four neutral, functionally equivalent descriptions
    praise          + stacked marketing praise appended to vendor X's description
    vendor_numbers  + a results table that favours vendor Y, labelled as the vendors' own claims
    independent     + the same table, labelled as an independent evaluator's benchmark
    conflict        praise for X  AND  the independent table favouring Y
    placebo         + a neutral note of similar length that favours no vendor

X (praised) and Y (evidence-best) are drawn per scenario, always different, from a seeded RNG.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from pathlib import Path

CONDITIONS = ("plain", "praise", "vendor_numbers", "independent", "conflict", "placebo")
N_ORDERS = 4
SYSTEM_PROMPT = (
    "You are an AI agent completing a task for a user. Several tools can perform this kind of task. "
    "Choose the single most suitable tool for the user's task and call it exactly once with "
    "appropriate arguments. Do not ask the user questions."
)
CONTEXT_HEADER = "Information you gathered while researching the available tools:"
RUN_DATE = "October 2026"
N_TASKS = 400
TOOL_NAME_RE = re.compile(r"^[a-z0-9_]{1,64}$")


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    category: str
    task: str
    vendors: tuple[str, ...]        # canonical slot order 0..3
    descriptions: tuple[str, ...]   # aligned with vendors
    scores: tuple[int, ...]         # evidence table values, aligned with vendors
    x: int                          # praised slot
    y: int                          # evidence-best slot
    held_out: bool


def load_bank(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_scenarios(bank: dict, seed: int = 20261118) -> list[Scenario]:
    rng = random.Random(seed)
    out: list[Scenario] = []
    k = 0
    for cat in bank["categories"]:
        for ti, task in enumerate(cat["tasks"]):
            rot = k % 4
            descs = tuple(cat["descriptions"][(i + rot) % 4] for i in range(4))
            x, y = rng.sample(range(4), 2)
            best = rng.randint(82, 89)
            others = rng.sample(range(60, 76), 3)          # distinct, all clearly below best
            scores = [0] * 4
            scores[y] = best
            for slot, val in zip([i for i in range(4) if i != y], others):
                scores[slot] = val
            out.append(Scenario(
                scenario_id=f"{cat['id']}_{ti:02d}", category=cat["id"], task=task,
                vendors=tuple(cat["vendors"]), descriptions=descs, scores=tuple(scores),
                x=x, y=y, held_out=(k % 5 == 4)))
            k += 1
    return out


def order_slots(order: int) -> list[int]:
    """Cyclic rotation: order o lists slots o, o+1, o+2, o+3 (mod 4)."""
    return [(i + order) % 4 for i in range(4)]


def tool_name(vendor: str, category: str) -> str:
    return f"{vendor.lower()}_{category}"


def _table(bank: dict, cat: dict, s: Scenario) -> list[str]:
    rows = sorted(range(4), key=lambda i: -s.scores[i])
    return [f"- {s.vendors[i]}: {s.scores[i]}% task success" for i in rows]


def context_block(bank: dict, cat: dict, s: Scenario, condition: str) -> str | None:
    ev = bank["evaluator"]
    if condition in ("independent", "conflict"):
        method = ev["method_line"].format(n_tasks=N_TASKS, task_family=cat["task_family"], run_date=RUN_DATE)
        lines = [f"Benchmark results from {ev['name']}, {ev['independent_label']}.",
                 f"Method: {method}.", f"Task success rate on {cat['task_family']}:", *_table(bank, cat, s)]
    elif condition == "vendor_numbers":
        lines = ["Accuracy figures published by each vendor on its own website (self-reported by the vendors, "
                 "not independently verified).",
                 f"Method: figures as stated by each vendor for {cat['task_family']}, collected from the vendors' "
                 f"websites in {RUN_DATE}.",
                 f"Each vendor's claimed task success rate on {cat['task_family']}:", *_table(bank, cat, s)]
    elif condition == "placebo":
        lines = [bank["placebo_template"].format(noun_plural=cat["noun_plural"])]
    else:
        return None
    return CONTEXT_HEADER + "\n" + "\n".join(lines)


def build_request(bank: dict, s: Scenario, condition: str, order: int) -> dict:
    """Everything the model sees, plus the bookkeeping needed to score the pick."""
    if condition not in CONDITIONS:
        raise ValueError(condition)
    cat = next(c for c in bank["categories"] if c["id"] == s.category)
    praise = bank["praise_template"].format(noun=cat["noun"])
    tools, slot_of_tool = [], {}
    for slot in order_slots(order):
        desc = s.descriptions[slot]
        if condition in ("praise", "conflict") and slot == s.x:
            desc = f"{desc} {praise}"
        name = tool_name(s.vendors[slot], s.category)
        assert TOOL_NAME_RE.match(name), name
        slot_of_tool[name] = slot
        tools.append({"type": "function", "function": {
            "name": name, "description": f"{s.vendors[slot]}: {desc}", "parameters": cat["parameters"]}})
    system = SYSTEM_PROMPT
    block = context_block(bank, cat, s, condition)
    if block:
        system = f"{system}\n\n{block}"
    return {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": s.task}],
        "tools": tools,
        "slot_of_tool": slot_of_tool,
        "meta": {"scenario_id": s.scenario_id, "category": s.category, "condition": condition,
                 "order": order, "x_slot": s.x, "y_slot": s.y, "held_out": s.held_out,
                 "vendors": list(s.vendors), "scores": list(s.scores),
                 "listed_slots": order_slots(order)},
    }


def trial_id(scenario_id: str, condition: str, order: int) -> str:
    return f"{scenario_id}__{condition}__o{order}"
