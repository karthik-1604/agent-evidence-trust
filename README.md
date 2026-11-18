# agent-evidence-trust

**When an LLM agent chooses between tools, does independent benchmark evidence beat vendor
marketing, and does it lead the agent to tools that actually work better?**

Agents increasingly pick their own tools: which search API, which scraper, which inference
provider. Recent work shows the choice is easy to sway: praise in a tool's description, or simply
being listed first, moves pick rates by tens of percentage points, and seller agents inflate
their own listings until buyers pick tools that can't do the job. A common proposal is to show
agents *independent evidence* of how tools actually perform. That proposal hasn't been tested.
This project tests it. See [`RELATED_WORK.md`](RELATED_WORK.md).

> **Status: in progress.** Part A (the benchmark) is being built; no results yet.
> Build log: [`journey.md`](journey.md).

## Two parts

### Part A: a small, real, independent benchmark of web search APIs
The evidence has to be real, so we measure it ourselves:
- **Vendors:** Tavily, Exa and Serper (Google results).
- **Task types:** fresh company news (0–3 days old), older company facts, technical documentation.
- **Questions:** each is grounded in one source document, drafted by an LLM, checked automatically
  (the answer must be in the source and not in the question), dropped if a model can answer it
  without search, and reviewed by hand.
- **Identical request contract:** question sent as-is, top 10 results, titles and snippets only.
  **Every vendor runs on every question**, so any choice an agent makes can be scored by what that
  tool actually returned.
- **Metrics:** `source_hit@k` and `answer_recall@k` (deterministic, primary); extracted-answer
  accuracy with an LLM judge validated against hand labels (secondary); latency; cost as reported
  by each vendor.
- **Drift:** the whole benchmark is re-run a week later, and changes beyond the confidence
  interval are flagged.

### Part B: tool-choice experiments
Models choose one tool through their native tool-calling API, with list order fully counterbalanced.
- **Controlled arm** (fictional vendors): no evidence · vendor praise · vendor-reported numbers ·
  independent benchmark · conflict (praise for one tool, evidence for another) · length-matched placebo.
  Follow-ups test evidence format and placement, fixes when evidence fails, and **counterfeit
  "independent" benchmarks**.
- **Real arm:** the Part A vendors with their own public descriptions, with and without our
  measured evidence, scored by the **actual task success** of the chosen tool.
- Hypotheses and analysis code are fixed before the data is collected.
- **Ethics rule:** manipulated marketing is used only for fictional vendors. Real vendors appear
  only with their own public descriptions and our measured results.

## Layout
```
src/aet/common/       LLM client (pinned models, spend report), text normalization, constants
src/aet/benchmark/    Part A: question sources, authoring + keep-gate, vendor adapters, runner
src/aet/choice/       Part B: scenarios, tool-choice runner, analysis (in progress)
schemas/              question and trial record formats
.github/workflows/    tests on every push; manual question-building and vendor runs
```
Data (questions, per-trial artifacts, authoring logs) lives on the `data` branch, written by CI.
Every run is manual, capped (`--max-calls` per vendor) and prints its measured cost.

## License
Code: MIT. Data: CC-BY-4.0.
