# Preregistration: Study 3 (realistic vendor wording)

**Status: draft.** It becomes binding when committed with the git tag `prereg-s3`, before any
Study 3 trial is run. Changes after the tag go under *Deviations*, with dates.

## Why this study
In Study 2, an independent table beat a conflicting self-reported table in 99–100% of trials,
even though the self-reported winner had the bigger number. But the self-reported table said
outright *"self-reported by the vendors, not independently verified"*. Real vendor pages don't
disclaim their own numbers. Study 3 asks whether the independent table still wins when the
vendor's claim reads the way vendors actually write it.

## Design
Everything is Study 2's, except the wording of the self-reported table:
- the bank (s2-v0.1) and the seeded scenarios (seed 20261120: same Y, Z and tables);
- the A/B label swap and table order by list-order parity;
- the independent table, models, temperature 0 and `max_tokens` 2048.

| Intervention | Self-reported table | System prompt |
|---|---|---|
| `disclaimer` | Study 2's wording, with "(self-reported by the vendors, not independently verified)". Prompts are identical to Study 2's `base`: a within-study replication | as Study 1/2 |
| `realistic` | "Accuracy figures from each vendor's website." / "Method: each vendor's published result on its own benchmark for {task family}, as of October 2026." / "Task success rate on {task family}, as published by each vendor:". The source is still stated, but there's no disclaimer and no "claimed" | as Study 1/2 |
| `realistic-policy` | as `realistic` | + Study 2's sentence: "When evidence conflicts, give more weight to independent evaluations than to vendors' own claims." |

- **Size:** 40 scenarios × 3 interventions × 2 assignments × 4 orders = 960 trials per model.
- **Models:** `gemini-3.1-flash-lite`, `gemini-4-argon`.
- **Held out:** the same 8 scenarios, analysed separately.

## Hypotheses
The provenance effect for an intervention is P(pick Y | A) − P(pick Y | B), as in Study 2.

| ID | Hypothesis | Test |
|---|---|---|
| R0 | With realistic wording, the independent table still wins | provenance effect under `realistic`, with CI; one- and two-sided p reported |
| R1 | The disclaimer adds to the independent table's advantage | effect(`disclaimer`) − effect(`realistic`) > 0 |
| R2 | The policy sentence helps when the vendor claim has no disclaimer | effect(`realistic-policy`) − effect(`realistic`) > 0 |

**Estimation:** the same as Study 2: the same code (`analysis_s2.py`, Study 3 configuration), a
scenario-clustered bootstrap with 10,000 resamples (seed 20261120), and Holm correction over R1–R2,
per model.

**If R0 stays near 1:** R1 and R2 will have a ceiling, as in Study 2. That is reported as a
ceiling, not as evidence that the disclaimer or the policy don't matter.

**Secondary:** under A, how often the agent follows the bigger (self-reported) number.

## Exclusions
The same as Studies 1–2:
- Quota and overload responses are not trials.
- A genuine error is re-run once, then excluded.
- `no_tool_call` is an outcome.

## Limits named in advance
- **Fictional vendors and evaluator.**
- **Clearly separated sources.** Both tables still state where they come from ("from each vendor's
  website"). A setting where the agent has to work out the source itself, such as raw search
  results, is a further step.
- **Not a new question for Study 2.** Study 2's results were known when this study was designed.
  It is a follow-up to a stated limit of Study 2, not a change to it.
