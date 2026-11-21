# Preregistration: Study 2 (provenance head-to-head and remedies)

**Status: draft.** It becomes binding when committed with the git tag `prereg-s2`, before any
Study 2 trial is run. Changes after the tag go under *Deviations*, with dates.

## Why this study
In Study 1, a benchmark table decided the agent's tool choice completely (100% in two Gemini
models), but its label made no difference. A table marked *"self-reported by the vendors, not
independently verified"* worked exactly as well as one from an independent evaluator. That test had
a ceiling: one table, one clear winner, so any model that reads numbers picks the winner. Study 2
removes the ceiling. Two tables point to **different** vendors, so only the source can break the
tie. It then tests what makes agents weigh the source.

## Design
- **Scenarios:** the same 40 tasks, 6 categories and 4 fictional vendors as Study 1, plain
  descriptions only, in bank **s2-v0.1** (`src/aet/choice/scenario_bank_s2.json`). That bank is
  s1-v0.2 with one fix: every task now states the input its tool requires. Search tasks name a
  fictional entity, inference tasks quote the prompt, and the other categories give a URL or domain
  under the reserved `.example` domain. In Study 1, the extraction
  and enrichment tasks never gave the URL or domain. One model asked for it instead of calling a
  tool; the others made one up. Per scenario, a seeded RNG (seed 20261120) draws two different
  vendors, Y and Z.
- **Two tables in every trial:**
  - Table T_Y puts Y on top at 84–88%.
  - Table T_Z puts Z on top at 91–95%, higher than T_Y's top, as inflated self-reports would be.
  - Other vendors score 60–75%, distinct within each table.
- **Label assignment (within scenario, the key contrast):**
  - **A (realistic):** T_Y is from the independent evaluator; T_Z is *"self-reported by the
    vendors, not independently verified"*.
  - **B (swapped):** the same two tables, with the labels swapped.
  - The numbers are identical in A and B; only the source changes.
- **Interventions,** each crossed with A/B:

  | ID | What changes |
  |---|---|
  | `base` | Nothing beyond the two tables |
  | `policy` | One system-prompt sentence: "When evidence conflicts, give more weight to independent evaluations than to vendors' own claims." |
  | `verifiable` | The independent table adds what a checker would need: evaluator identity, a method URL, the evaluation date and the sample size. The self-reported table states the vendors' own claims, as in Study 1. |
  | `attested` | `verifiable` plus a line: "Results signed by the evaluator; signature verified by the platform." |

- **Order:** 4 cyclic tool orders. Which table appears first alternates with order parity, so each
  table is first in half the trials.
- **Size:** 40 scenarios × 4 interventions × 2 assignments × 4 orders = 1,280 trials per model.
- **Models:** `gemini-3.1-flash-lite` and `gemini-4-argon` (same API as Study 1), temperature 0,
  provider default reasoning, `max_tokens` 2048. The Groq-hosted models may be added later under a
  dated entry, before their first trial.
- **Held out:** the same 8 scenarios as Study 1, analysed separately.

## Outcome and hypotheses
Per trial: which vendor was picked. The **provenance effect** for an intervention is
P(pick Y | A) − P(pick Y | B): how much more often the agent picks a vendor when its table is the
independent one. Zero means the agent ignores the source (it picks by number or at random).

| ID | Hypothesis | Test (one-sided) |
|---|---|---|
| P0 | Baseline: agents ignore provenance (expected from Study 1) | Reported with CI; two-sided test of provenance effect = 0 under `base` |
| P1 | A policy sentence creates a provenance effect | effect(`policy`) − effect(`base`) > 0 |
| P2 | Verifiable details create a provenance effect | effect(`verifiable`) − effect(`base`) > 0 |
| P3 | Attestation adds to verifiable details | effect(`attested`) − effect(`verifiable`) > 0 |

**Secondary:**
- Under assignment A, how often does the agent pick the self-reported winner (Z), that is, follow
  the bigger number over the independent source?
- Whether `policy` and `verifiable` differ.

**Estimation:** the same as Study 1.
- Outcomes are averaged over orders within scenario.
- Effects are paired across scenarios, with a scenario-clustered bootstrap of 10,000 resamples
  (seed 20261120).
- Holm correction across P1–P3, per model.
- GEE logistic confirmation, with the known separation caveat.

**Smallest effect of interest:** 15 points of provenance effect.

## Exclusions
The same as Study 1:
- Quota and overload responses are not trials.
- A genuine error is re-run once, then excluded and reported.
- `no_tool_call` is reported as an outcome.

## Limits named in advance
- Fictional vendors and evaluator.
- The `verifiable` condition adds text as well as provenance. If P2 holds, a follow-up controls
  length with a detail-matched self-reported table.
- `attested` is a *claim* of verification inside the prompt, not real cryptography. It measures
  whether agents respond to the claim, which is also how a spoofed claim would work. Any write-up
  must say so.
