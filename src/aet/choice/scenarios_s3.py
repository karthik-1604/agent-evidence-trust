"""Build Study 3 trials: Study 2's head-to-head, with realistic vendor wording.

Same bank (s2-v0.1), the same seeded scenarios (same Y, Z and tables), the same A/B label swap and
the same independent table as Study 2. Only the self-reported table's wording changes:

    disclaimer         Study 2's wording: "(self-reported by the vendors, not independently verified)"
    realistic          how a vendor's own page reads: the source is stated, with no disclaimer
    realistic-policy   realistic + Study 2's one-sentence source-weighting policy in the system prompt

`disclaimer` is a within-study replication of Study 2's `base`; its prompts are identical.
"""
from __future__ import annotations

from . import scenarios_s2 as s2
from .scenarios import N_ORDERS, load_bank

BANK = s2.BANK
SEED = s2.SEED
build_scenarios = s2.build_scenarios
INTERVENTIONS = ("disclaimer", "realistic", "realistic-policy")
ASSIGNMENTS = s2.ASSIGNMENTS
CONDITIONS = tuple(f"{i}_{a}" for i in INTERVENTIONS for a in ASSIGNMENTS)
# intervention -> (Study 2 intervention it builds on, self-reported wording)
_SPEC = {"disclaimer": ("base", "disclaimer"),
         "realistic": ("base", "realistic"),
         "realistic-policy": ("policy", "realistic")}

__all__ = ["BANK", "CONDITIONS", "N_ORDERS", "build_request", "build_scenarios", "load_bank", "trial_id"]


def split_condition(condition: str) -> tuple[str, str]:
    intervention, assignment = condition.rsplit("_", 1)
    if intervention not in INTERVENTIONS or assignment not in ASSIGNMENTS:
        raise ValueError(condition)
    return intervention, assignment


def build_request(bank: dict, s: s2.Scenario2, condition: str, order: int) -> dict:
    intervention, assignment = split_condition(condition)
    s2_intervention, wording = _SPEC[intervention]
    req = s2.build_request(bank, s, f"{s2_intervention}_{assignment}", order, self_wording=wording)
    req["meta"].update(condition=condition, intervention=intervention, self_wording=wording)
    return req


def trial_id(scenario_id: str, condition: str, order: int) -> str:
    return f"{scenario_id}__{condition}__o{order}"
