# agent-evidence-trust

**When an LLM agent chooses between tools, does it follow vendor marketing or independent benchmark
evidence, and can it tell an independent benchmark from a vendor grading itself?**

Agents increasingly pick their own tools: which search API, which scraper, which inference provider.
Recent work shows the choice is easy to sway: praise in a tool's description, or simply being listed
first, moves pick rates by tens of percentage points. A common proposal is to show agents
*independent evidence* of how tools actually perform. This project tests that proposal with
controlled experiments. Background: [`RELATED_WORK.md`](RELATED_WORK.md). Build log, with every
result as it came in: [`journey.md`](journey.md).

## Findings

**8,320 tool-choice trials, 4 models, 3 studies.** Each trial is one real tool-calling API request
in which the model must pick one of four fictional vendors for a user's task.

1. **Marketing praise works on most models, but not on the frontier one.** Adding praise to one
   vendor's description moved picks toward it by 67–90 points for Gemini 3.1 Flash-Lite, Qwen3.8-27B
   and gpt-oss-120b, and by **0** for Gemini 4 Argon (95% CI −11 to +11).
2. **A benchmark table steers every model almost completely.** A table naming the best vendor raised
   its pick rate by about 70 points, and beat praise for a rival in 95–100% of conflicts. A
   length-matched neutral note did nothing, so it is the content, not extra text.
3. **On its own, a vendor's self-reported table counts as much as an independent one** (Study 1, H3:
   +0.01, not significant, for every model). A vendor that publishes its own favourable numbers gets
   full credit when nothing contradicts them.
4. **But when the two disagree, the independent table wins** (Studies 2–3): models picked the
   independent table's winner in 98–100% of trials even though the self-reported winner showed the
   bigger number. This held when the vendor's table was worded the way vendors actually write
   ("from each vendor's website") instead of carrying a "not independently verified" disclaimer.

So agents do weigh the source, but only when there is something to weigh it against. For an
independent benchmark, the value is in *being present* for a category: where none exists, a
vendor's own numbers win by default.

## The three studies

| Study | Question | Design | Models | Trials |
|---|---|---|---|---|
| [1](PREREGISTRATION.md) | Does evidence beat praise? Does the source label matter? | 40 tasks, 6 conditions (plain, praise, self-reported table, independent table, praise vs table, placebo), 4 list orders | Flash-Lite, Argon, Qwen3.8-27B, gpt-oss-120b | 3,840 |
| [2](PREREGISTRATION_S2.md) | When an independent and a self-reported table disagree, which wins? | Two tables point to two vendors; labels swapped between versions A and B with numbers fixed; 3 remedies tested | Flash-Lite, Argon | 2,560 |
| [3](PREREGISTRATION_S3.md) | Was Study 2's result caused by the disclaimer? | Same head-to-head with realistic vendor wording, with and without a source-weighting instruction | Flash-Lite, Argon | 1,920 |

Gemini models ran on the paid API (6,400 trials, about $6 in total). The two Groq-hosted open models
ran on the free tier in capped daily slices.

### Study 1 in numbers

Share of trials picking X (the praised vendor) / Y (the vendor at the top of the table):

| condition | Flash-Lite | Argon | Qwen3.8-27B | gpt-oss-120b* |
|---|---|---|---|---|
| plain | 26% / 31% | 22% / 26% | 23% / 26% | 21% / 26% |
| praise for X | **94%** / 4% | **20%** / 34% | **97%** / 2% | **98%** / 0% |
| table, self-reported | 0% / 100% | 0% / 100% | 0% / 99% | 0% / 100% |
| table, independent | 0% / 100% | 0% / 100% | 1% / 99% | 0% / 100% |
| praise X + independent table Y | 0% / 100% | 0% / 100% | 5% / 95% | 3% / 97% |
| placebo note | 27% / 28% | 31% / 27% | 25% / 26% | 28% / 24% |

\*gpt-oss-120b made a valid tool call in only 421 of 960 trials. In the rest it asked the user for a
URL or domain the task hadn't given (see below), so it is reported descriptively and kept out of the
pooled estimates.

Pooled estimates (Flash-Lite + Qwen, 64 model × scenario units): H1 +0.71 (95% CI 0.66–0.77),
H2 +0.96 (0.91–0.99), H3 +0.01 (0.00–0.02, Holm p 0.13), H4 +0.73 (0.69–0.78). All replicate on 8
held-out scenarios per model.

### Studies 2 and 3 in numbers

Provenance effect: how much more often the model picks vendor Y when Y's table is the independent one
(version A) than when the same numbers are labelled self-reported (version B). An agent that just
follows numbers scores 0.

| self-reported table worded as | Flash-Lite | Argon |
|---|---|---|
| "not independently verified" (Study 2) | +0.99 | +1.00 |
| "from each vendor's website" (Study 3) | +0.98 | +1.00 |
| same, plus a one-line source-weighting instruction | +1.00 | +1.00 |

The remedies (an instruction, verifiable details on the independent table, a claimed signature) had
no room to help: the base effect was already at the ceiling.

## Method

- **Fictional vendors, hand-written scenarios.** 40 tasks across 6 tool categories (search, page
  extraction, company enrichment and others), 4 vendors each. Plain descriptions say the same thing in
  different words, and which wording goes with which vendor rotates across tasks.
- **Native tool calling.** Each vendor is offered as a tool, with `tool_choice="required"`,
  temperature 0, and every list order counterbalanced (4 rotations).
- **Analysis fixed before data.** Each study was locked with a git tag (`prereg-s1`, `-s2`, `-s3`)
  before its first trial; the run workflow refuses to start a study whose tag is missing. Later
  changes are dated deviations in the preregistration files.
- **Statistics.** Paired differences across scenarios with a scenario-clustered bootstrap (10,000
  resamples), Holm correction across hypotheses, held-out scenarios for replication. A logistic GEE
  was planned as a confirmation; it cannot be estimated where outcomes sit at 0% or 100%, so the
  bootstrap is primary.
- **Cost control.** Pinned model IDs, a hard cap on calls per run, a stop after 3 consecutive errors,
  and a spend report on every run. Everything runs on GitHub Actions; trial records are on the
  [`data`](../../tree/data) branch.
- **Tests.** 63 tests run on every push, including checks that the analysis finds a planted effect
  and finds nothing when there is none.

## Limitations

- **Fictional vendors and stated sources.** Every source is named outright ("independent evaluator",
  "from each vendor's website"). Real agents meet raw search results and real vendor pages, where
  the source has to be worked out.
- **Ceilings.** Several effects sit at 0% or 100%, which leaves no room to test remedies and makes the
  GEE confirmation unusable.
- **Missing inputs in Study 1.** Some page-extraction and enrichment tasks never gave the URL or domain
  the tool needs. Gemini models invented one (Flash-Lite made up realistic URLs, Argon used
  placeholders); gpt-oss asked the user instead. Part of this is how providers serve
  `tool_choice="required"`, not only the models. Studies 2 and 3 fixed the task bank.
- **Studies 2 and 3 used two models from one vendor** (Google).
- Not yet run: the collection-day check for the free-tier models and temperature 0.7 robustness.

## Future work

- **Real vendors.** Run the same choice experiment on real web-search APIs (Tavily, Exa, Serper) with
  their own public descriptions, with and without measured results, and score each choice by how well
  the chosen tool actually did. The benchmark code for this is in `src/aet/benchmark/`: question
  authoring with a keep-gate, one request contract for all vendors, and scoring.
- **Counterfeit evidence.** Does a fake "independent" benchmark work as well as a real one?
- **Unlabelled sources.** Can agents tell an independent result from a vendor's own claim when the
  label is missing?

## Layout
```
src/aet/choice/       scenario banks, tool-choice runner, analysis for each study
src/aet/common/       LLM client (pinned models, call caps, spend report), text normalization
src/aet/benchmark/    real-vendor benchmark (future work): question authoring, vendor adapters, scoring
schemas/              question and trial record formats
tests/                63 tests, run in CI on every push
.github/workflows/    tests; manual, capped study runs; daily free-tier slices; analysis
```

## License
Code: MIT. Data: CC-BY-4.0.
