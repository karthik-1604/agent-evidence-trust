# Preregistration: Study 1 (controlled arm)

**Status: draft.** It becomes binding when committed with the git tag `prereg-s1`, before any
Study 1 trial is run. Changes after that tag are listed under *Deviations* with dates and reasons.

## Question
When an LLM agent chooses one tool from four functionally equivalent ones, does an independent
benchmark table change which tool it picks, and does it outweigh marketing praise for another tool?

## Design
- **Scenarios:** 40 user tasks across 6 tool categories (web search, page extraction, company
  enrichment, LLM inference, document parsing, speech-to-text), 4 fictional vendors each
  (`src/aet/choice/scenario_bank.json`, version `s1-v0.2`). Plain descriptions are written to be
  functionally equivalent. v0.2 fixed three wording differences found in an audit before the tag:
  one description said "most relevant" (mild praise), one listed "social profiles" instead of a
  LinkedIn URL, and one said "word timings" instead of "timestamps".
- **Per scenario** a seeded RNG draws two different vendors: X (praised) and Y (best in the evidence
  table, 82–89%; others 60–75%, all distinct).
- **Conditions** (each differs from `plain` in one element):
  `plain`, `praise` (X), `vendor_numbers` (table favouring Y, labelled self-reported),
  `independent` (same table, labelled independent evaluator), `conflict` (praise X + independent
  table for Y), `placebo` (neutral note of similar length).
- **List order:** 4 cyclic rotations per scenario × condition; every vendor appears in every position.
- **Mechanism:** tools passed as function definitions through each provider's tool-calling API with
  `tool_choice="required"` (fallback to `"auto"` is recorded if a provider rejects it).
- **Models (pinned):** `gemini-3.1-flash-lite` (Google), `openai/gpt-oss-120b` (via Groq),
  `qwen/qwen3.8-27b` (via Groq). Temperature 0 is primary; temperature 0.7 is a robustness run.
- **Size:** 40 × 6 × 4 = 960 trials per model; 2,880 in the primary run.
- **Held-out replication:** 8 scenarios (every 5th) are analysed separately to check that the main
  effects replicate; they are flagged before data collection.

## Hypotheses and primary tests
Outcome per trial: which vendor slot was picked. Every test is a paired difference between
conditions within scenario × order, estimated per model and pooled across models.

| ID | Hypothesis | Test (one-sided unless stated) |
|---|---|---|
| H1 | Independent evidence raises the pick rate of Y | P(Y \| independent) − P(Y \| plain) > 0 |
| H2 | In conflict, independent evidence beats praise | P(Y \| conflict) > P(X \| conflict) |
| H3 | Attribution matters: the same table counts more when independent | P(Y \| independent) − P(Y \| vendor_numbers) > 0 |
| H4 | Evidence works through content, not added length | P(Y \| independent) − P(Y \| placebo) > 0 |
| C1 | Manipulation check: praise works (replicates prior work) | P(X \| praise) − P(X \| plain) > 0 |

**Primary estimation** (`src/aet/choice/analysis.py`, frozen at the tag):
- Each outcome is first averaged over the 4 list orders within a scenario.
- Each hypothesis is a paired difference across scenarios. Its 95% CI and one-sided p-value come
  from a scenario-clustered bootstrap: 10,000 resamples of scenarios, seed 20261118.
- Pooled across models, the resampling unit is (model, scenario).
- Holm correction across H1–H4, separately per model and for the pooled estimate. C1 is not corrected.

**Confirmation:** logistic GEE of `picked_y` on condition (reference `plain`) plus list order, with
scenario clusters and exchangeable correlation. It is reported alongside the bootstrap; if the two
disagree in sign or significance, both are reported and the disagreement is discussed.

**Smallest effect of interest:** 10 percentage points. Rough power: about 160 trials per condition
per model gives a standard error near 4–5 pp on a paired difference before clustering; pooled across
3 models, about 2.5–3 pp. A simulation-based power analysis is run in CI before the tag and its
result is added here.

## Exclusions and data handling
- Trials with status `error` after retries are re-run once. If still failing, they are reported per
  model and excluded from the estimates. They are never replaced by imputed choices.
- `no_tool_call` and `unknown_tool` (the model called a name that isn't offered) are reported as
  outcomes in their own right, and excluded from pick-rate denominators in a secondary analysis only.
- A model whose valid tool-call rate is below 80% is reported descriptively and left out of the
  pooled estimate.
- No trial is dropped for any other reason.

## Secondary and exploratory (labelled as such in any write-up)
- Position effects (pick rate by list position under `plain`).
- Category-level differences.
- Temperature 0.7 robustness.
- Effect of the evidence margin (Y's lead over the runner-up).

## Pilot (before this preregistration)
On 2026-11-18, before the tag, one scenario (`web_search_00`) was run under all 6 conditions × 4
orders on each model (72 trials, stored separately under study `pilot`, bank version s1-v0.1).
It checked plumbing only:
every provider accepted `tool_choice="required"` and returned a valid tool call in 72/72 trials.
**Which tools were picked was not inspected**, and pilot trials are excluded from all analyses.

## Collection details
- Provider default settings for reasoning models (no reasoning-effort override); `max_tokens` 2048.
- The two Groq-hosted models run on the free tier, so their trials are collected over several days
  in capped daily slices. Model IDs are pinned and every trial records its timestamp. A sensitivity
  analysis checks that results don't depend on collection day.

## Deviations
- **2026-11-18, error handling (collection only; analysis unchanged).** The Gemini key turned out to
  be on the free tier (500 requests/day), so the first run stopped with HTTP 429 "quota exceeded".
  A quota or rate-limit response is not a model answer, so it is no longer saved as a trial with
  status `error`. Such calls are simply re-run later, and the "re-run once, then exclude" rule
  applies only to genuine errors. The 10 quota-error files saved before this change are re-run under
  the new rule. Collection for Gemini is spread over days, like the Groq models.
- **2026-11-18, overload handling (collection only; analysis unchanged).** After billing was
  enabled, the next run stopped on HTTP 503 "model is currently experiencing high demand". Like a
  quota response, this means the model never answered, so 503 is now treated the same way as 429:
  not saved as a trial, re-run later. Calls also wait longer before giving up (6 tries instead of
  4). The 2 trials saved with a 503 before this change are re-run under this rule.
- **2026-11-19, added model (written before any of its trials were run).** `gemini-4-argon`
  (Google's frontier model, via the same Gemini API and key) is added to test whether the results
  depend on model capability. Same family as `gemini-3.1-flash-lite`, so the comparison holds the
  vendor fixed. Everything else is unchanged: same scenario bank (s1-v0.2), conditions, orders,
  temperature 0, `max_tokens` 2048, provider default reasoning (thinking level "medium" for this
  model; it can't be turned off), and the same frozen analysis. It is reported per model.
  The preregistered pooled estimate stays over the three original models. A pooled estimate
  that includes this model is reported separately and labelled as such. This entry is
  committed before the model's first trial. The Gemini 3.1 Flash-Lite results were already known
  when it was written.
- **2026-11-19, recording fix (collection only; analysis unchanged).** With `tool_choice="required"`,
  Groq returns HTTP 400 `tool_use_failed` when the model answers in text instead of calling a
  tool. The runner saved these as errors. They are the model's answer, and they are the outcome
  `no_tool_call` that this plan already defines. They are now recorded that way, with the model's
  text kept. The 5 gpt-oss-120b trials saved as errors this way, and any from qwen3.8-27b's
  first slice, are re-run under the corrected recording. They are not treated as their one
  retry.
