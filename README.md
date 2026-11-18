# search-freshness-bench

**How long after a fact is published does each web search API return it to an agent?**

Agents increasingly answer questions about recent events: funding rounds, product launches,
executive changes. A web search API that hasn't indexed yesterday's announcement gives the agent
nothing to ground on, or worse, something stale. Search APIs are usually compared on accuracy
over a fixed question set, but that number also depends on *when* the benchmark was run. On news
questions, a vendor evaluated a few days later has had more time to index the answers. This
benchmark measures that effect directly, per vendor.

> **Status: in progress.** Design and schemas are in place; first results will be added here when
> the first snapshot has run. See [`journey.md`](journey.md) for the build log.

## Design

### Questions grounded in press releases
- Each question comes from a single press release on a public newswire, which gives an exact
  publication timestamp and one source URL that holds the answer.
- An LLM drafts a factual question whose answer appears only in that release (a figure, a name,
  a date). Every question is then **reviewed by hand** (accepted, edited or rejected) before use.
- **Keep-gate:** a question is dropped if a model answers it correctly *without* search. The answer
  has to be found, not recalled.

### Two measurement designs
Search APIs can't be queried "as of" a past date, so the index can't be rewound. Instead:

1. **Cross-sectional snapshot.** Sample releases whose age at query time spans about 1 hour to
   21 days, stratified by age bucket, and query every vendor once at the same moment. For each
   question we observe only whether the answer is retrievable *yet*: in survival-analysis terms,
   *current-status data*. That is enough to estimate P(retrievable by age *a*) for each vendor
   from a single run.
2. **Panel follow-up.** Re-query fresh questions at fixed ages (6h, 24h, 72h, 7d). Because each
   question is now followed over time, this checks the snapshot curve *within* question. It also
   answers the practical question directly: **how much does a vendor gain from being benchmarked
   *d* days later on the same questions?**

The snapshot's weakness is that questions of different ages are different questions. The panel
exists to check that this confound isn't driving the curve.

### Request contract (identical for every vendor)
One request per question, sent as-is, with no query rewriting; top 10 results; titles and snippets
only, no page fetch. The question text, result count and timeout are fixed across vendors.

### Metrics
| Metric | Type | Definition |
|---|---|---|
| `source_hit@k` | deterministic | the release URL (normalized) appears in the top-k results |
| `answer_recall@k` | deterministic | the gold answer or an accepted alias appears in the top-k titles or snippets after normalization |
| `extracted_accuracy` | LLM-judged | an extractor model answers from the snippets; a judge from a *different* model family grades it against the gold answer |
| latency, cost | measured | wall time of the search request; list-price cost per call |

The judge is validated against hand labels on a sample (agreement and Cohen's kappa are reported).
Deterministic metrics are the primary results.

### Uncertainty
Every curve and vendor difference gets **question-clustered bootstrap** confidence intervals. The
same questions go to every vendor, so vendor comparisons are paired. Failures (timeouts, errors,
empty results) stay in the denominator.

## Repository layout
```
schemas/                 JSON schemas: question records and per-trial artifacts
src/sfb/newswire.py      press-release listing archive + release pages (age-stratified sampling)
src/sfb/author.py        question drafting, deterministic validation, keep-gate
src/sfb/normalize.py     text normalization and answer matching shared by every stage
src/sfb/build_questions.py   builds a batch; writes questions, the full authoring funnel, a review file
.github/workflows/       tests on every push; manual question-building run (writes to the `data` branch)
journey.md               build log
```
Benchmark data lives on the `data` branch, written by CI.
More directories are added as each stage lands (ingest, authoring, runner, scoring, analysis).

## Reproducibility
Each trial is written as one immutable JSON artifact keyed by (question, vendor, probe time),
recording the exact request, raw response, timestamps and cost. Runs are resumable and idempotent.
Collection runs on a schedule in CI; no local compute is required.

## Related work
- Vu et al., *FreshLLMs: Refreshing Large Language Models with Search Engine Augmentation* (2023),
  the FreshQA benchmark: freshness from the *model's* side. This project measures it from the
  *search API's* side.
- Miller, *Adding Error Bars to Evals* (2024): clustered standard errors and paired comparisons for evals.

## License
MIT. Benchmark data: CC-BY-4.0 (questions link to their public source releases).
