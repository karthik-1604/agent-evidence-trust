# Build log

## Day 1 (later): the question changed

The freshness benchmark below was a methodology question: is a benchmark fair if vendors are
measured on different days? Reading the recent literature turned up a bigger, untested one.
Agents are easily swayed by what sellers write (praise +43 pts, first position +72 pts in one
study; buyer task success falling from 89% to about 30% in a market simulation). The usual
proposed remedy, showing agents independent evidence of how tools actually perform, has not been
tested (see `RELATED_WORK.md`).

So the project became: **does independent benchmark evidence beat vendor marketing in agent
tool choice, and does it lead to tools that actually work better?**

Nothing below is wasted. The question builder becomes the source of real benchmark questions,
and the freshness idea survives as one task type ("fresh company news"). The project needs a
*real* benchmark underneath. With fictional tools, the "right" answer would just be whatever the
fictional benchmark says, and the study could only measure obedience, not outcomes.

**Vendor adapters.** Tavily, Exa and Serper behind one interface with one request contract. Each
adapter records the cost *the vendor reports* in its response, rather than a price we assumed.
The runner is resumable (an existing trial file is never redone) and takes a mandatory hard cap
on calls per vendor.

**Smoke test (3 questions × 3 vendors, 9 calls): all succeeded.** Exa's self-reported cost was
$0.007 per call. Two findings change the scoring plan:
1. All three vendors already returned a release **8 hours** after publication. Indexing of
   newswire content is fast, so if vendors differ on freshness, the difference is in hours,
   and the "fresh" task type needs questions under about 6 hours old.
2. Serper returned the **Polish-language copy** of a release (`/pl/komunikat-prasowy/...`), and
   Exa returned a *different* release from the same company. An exact-URL `source_hit` would
   score the first as a miss, which is wrong. Source matching needs to recognise translated and
   syndicated copies of the same release; answer recall doesn't depend on the URL at all.

## Day 2: Study 1 built before the benchmark

**Reordered:** the core experiment doesn't need the real benchmark, so it comes first.

**Scenario bank** (`src/aet/choice/scenario_bank.json`): 40 user tasks across 6 tool categories,
4 fictional vendors each, written by hand rather than generated, so every word can be justified.
- The four plain descriptions in a category say the same thing in different words; which wording
  goes with which vendor rotates across tasks.
- Per task, a seeded RNG picks X (gets the praise) and Y (tops the evidence table), always different.

**Six conditions, each changing one thing:** plain · praise for X · a results table favouring Y
labelled *self-reported by vendors* · the same table labelled *independent evaluator* · praise for
X plus the independent table for Y · a neutral placebo note. The placebo was lengthened after a
length check showed it at about 70% of the evidence block, so "more text" can't explain an effect.

**Order:** 4 cyclic rotations, so every vendor appears in every list position once.

**Analysis frozen before data:**
- Paired differences over scenarios, scenario-clustered bootstrap, Holm correction; GEE as a confirmation.
- The mixed-effects model from the first draft was dropped: it's fiddly to fit reliably in Python,
  and the clustered bootstrap answers the same question with fewer assumptions.
- The analysis is tested on synthetic data with known effects (it must find a planted effect and
  must not find one when none exists).

**Pilot (plumbing only):** one scenario, all conditions and orders, on all three models: 72/72
valid tool calls, every provider accepted `tool_choice=required`, about $0.01 total. Which tools
were picked was deliberately not looked at. The pilot also measured tokens per call, which set the
daily slice sizes for the free-tier models (about 3–4 days to finish Study 1).

**Part A scoring, shaped by the smoke test:**
- *Source hit* accepts the exact URL, any URL with the same newswire release ID (translations: the
  Polish copy shares the English release's ID), or a near-identical title on another site
  (syndication). A strict exact-URL version is reported too.
- *Answer recall* needs the answer **and** an anchor (the company name) in the same result. One
  smoke-test question had the answer "five", and the results were unrelated nanoparticle pages, so
  any stray "5" would have counted. The raw, unanchored version is reported alongside.

**Real-arm descriptions:** taken verbatim from the vendors' own agent tools (official MCP servers
for Tavily and Exa, with commit SHAs). Serper publishes none, so the most-used community server
stands in, which is a stated limitation. Even here, vendors already write *for agents*: one
description tells the agent to use it "before answering any question about specific facts".

**Plan locked** (tag `prereg-s1`) after an audit of the scenario bank found three wording
differences that would have favoured particular vendors: "most relevant" (mild praise), "social
profiles" vs "LinkedIn URL", and "word timings" vs "timestamps". All fixed (bank v0.2) before the tag.

**First Gemini run stopped at 402 of 960 calls** with repeated HTTP 429 (rate limit), via the
3-errors-in-a-row stop. Two runner fixes, neither touching the frozen analysis:
1. The error body is now saved: it says *which* limit was hit (per minute or per day).
2. Errored trials can be re-run once, as preregistered. Before, an error file counted as
   "done" and would never have been retried.

The saved body then showed the real cause: the calls were being counted against the **free-tier**
limit (500 requests per day). Once paid usage applied, the next run hit HTTP 503 "high demand"
instead. A quota refusal isn't a model answer, so it shouldn't count as a failed trial
that gets excluded. Rate-limit (429) and overload (503) responses are now not saved at all and are
simply re-run. Both changes are logged as dated deviations in the preregistration; the analysis
itself didn't change.

## Day 1 — 2026-11-18: question and design

**Question.** On news-style questions, a search API benchmarked later gets an advantage: it has had
more time to index the answers. How big is that, and how does it differ by vendor?

**First idea: wait.** Collect fresh questions and re-query them at 6h, 1d, 3d, 7d and 14d. That
gives clean within-question curves, but the first full curve only exists after two weeks.

**Can it be backdated?** Not literally. Search APIs return what their index holds *now*, and
date-filter parameters filter by publication date; they don't rewind the index. But questions
whose sources were published 1 hour to 21 days ago can all be queried *today*. Each one shows
only whether its answer is retrievable yet, which is *current-status data*, and that is enough to
estimate P(retrievable by age) from a single snapshot.

**The catch.** In a snapshot, a 10-day-old question and a 2-hour-old question are different
questions. Older releases might come from bigger companies or easier topics. So the snapshot
gets a panel follow-up: fresh questions re-queried at fixed ages, which checks the curve within
question. Both designs share one question format and one trial format (`schemas/`).

**Decisions:**
- Deterministic metrics (source URL hit, answer string recall) are primary; the LLM judge is
  secondary and gets validated against hand labels.
- Every question is reviewed by hand before use. A keep-gate drops anything a model can
  answer without search.
- Failures stay in the denominator.
- Real request time is logged, and age is computed from it, never from the schedule.

**Checked today:** the newswire listing pages reach back at least two weeks with
minute-level timestamps, so the snapshot can be sampled across the full age range.

## Day 1, continued: question builder

**Sampling by age without crawling everything.** The listing archive is newest-first, so page
number tracks age. A binary search over page numbers finds each age bucket's page range in about
10 requests, and questions are then sampled from random pages inside that range.

**Each draft passes three filters before it counts:**
1. *Deterministic validation.* The answer (or an alias, or a numeric variant such as
   "$40 million" / "40M" / "40000000") must appear in the release text, and must *not* appear in
   the question.
2. *Keep-gate.* A model from a different family than the author answers with no search; if it
   gets it right, the question is dropped.
3. *Human review.* A review file per batch is marked accepted / edited / rejected by hand.

Every candidate goes to a log with the reason it was kept or dropped, so the funnel itself is
reported, not just the survivors.

**Review vs. time.** Reviewing takes hours, and a 2-hour-old question would age out of its bucket
in the meantime. So the snapshot queries every candidate immediately, and review then filters
which questions enter the analysis. Review is done without seeing any search results, so it
can't be biased by them.

**One rule in the authoring prompt matters more than it looks:** the fact must be *new in this
release* (amount raised, new hire), not background (HQ, founding year). A background fact may
already be indexed from older pages, which would make a fresh question look "found" for the
wrong reason. The prompt can't guarantee this, which is one more reason the `source_hit@k`
metric (did *this release's* URL come back?) is reported alongside answer recall.

## Day 1, continued: first pilot runs failed, cheaply

- **Run 1:** auto-selecting "the newest Flash model" picked a model whose first call took more
  than 120 s, and the client didn't retry network timeouts.
- **Run 2:** every authoring call returned 404, because that model is closed to new API users.
  404s aren't billed, but nothing was produced.
- **Also caught:** the keep-gate fell back to a reasoning model with a 64-token cap. It would have
  spent the tokens thinking and returned an empty answer, and empty counted as "can't answer",
  so every question would have passed the gate.

**Fixes, all about cost and silent failure:**
1. Models are **pinned**, never auto-upgraded (a newer model can cost several times more). If a
   pinned model is missing, the run stops and says so instead of switching.
2. The author is a Flash-Lite model: this is structured extraction, and Lite is enough.
3. **Free pre-filters run before any paid call:** law-firm investor notices, non-English
   releases (a function-word ratio check), and too-short texts.
4. The run **stops after 3 consecutive LLM errors** instead of trying every candidate.
5. An empty model answer is an error, never a pass.
6. Every run prints tokens used and an estimated cost per model.

## Day 3: first model done (Gemini 3.1 Flash-Lite, 960/960 valid)

Billing was moved to the paid tier and the remaining 546 trials ran without an error (about
$0.10 in total for the model). The preregistered analysis ran on GitHub Actions, unchanged.

| condition | picked X (praised) | picked Y (top of table) |
|---|---|---|
| plain | 26% | 31% |
| praise for X | **94%** | 4% |
| table, labelled self-reported | 0% | **100%** |
| table, labelled independent | 0% | **100%** |
| praise for X + independent table for Y | 0% | **100%** |
| placebo note | 27% | 28% |

- **H1 supported:** independent evidence raised Y's pick rate by 68 pts (95% CI 60–76).
- **H2 supported:** in the conflict condition the table beat the praise in every trial.
- **H4 supported:** +72 pts over the placebo, so it's the content, not the extra text.
- **C1 (manipulation check) worked:** praise alone moved picks to X by 67 pts.
- **H3 not supported:** the "self-reported by vendors" label made no difference at all; both
  versions of the table got 100%. The model follows any table of numbers and ignores who produced it.
- All effects replicate on the 8 held-out scenarios.
- The GEE confirmation agrees in direction, but its coefficients are inflated (about 24 on the
  log-odds scale) because the outcome is perfectly separated at 100%. The bootstrap stays primary.

**The H3 result is the important one.** Benchmark tables steer this agent completely, but it can't
tell an independent evaluation from a vendor grading itself. A vendor that publishes its own
favourable table gets the same effect as an honest independent one. That points the next study at
*making provenance count*: what would get an agent to discount self-reported numbers?

**Exploratory (not preregistered):** with no extra information, picks pile up on the last listed
tool (86 of 160) and the first (57); the second position got 1.

**Analysis seen before the other two models ran.** From here on, nothing in Study 1's design,
scenario bank or analysis changes. The two Groq-hosted models run under the same locked plan.

## Day 3, later: a frontier model (Gemini 4 Argon, 960/960 valid)

Added under a dated preregistration entry written before its first trial. It ran on the same
API, bank, conditions and analysis. It cost about $1.32 at reported token counts.

| condition | Flash-Lite: picked X / Y | **Argon: picked X / Y** |
|---|---|---|
| plain | 26% / 31% | 22% / 26% |
| praise for X | **94%** / 4% | **20%** / 34% |
| table, self-reported | 0% / 100% | 0% / **100%** |
| table, independent | 0% / 100% | 0% / **100%** |
| praise X + independent table Y | 0% / 100% | 0% / **100%** |
| placebo | 27% / 28% | 31% / 27% |

- **C1 fails for Argon:** praise had no effect (0 pts, 95% CI −11 to +11). The frontier model
  ignores marketing adjectives that move the small model by 67 pts.
- **H1, H2, H4 hold** (+73, +100, +73 pts) and replicate on the held-out scenarios.
- **H3 still fails:** a table labelled "self-reported by vendors" works exactly as well as an
  independent one, 100% in both.
- Position bias is much weaker for Argon (plain: 73/31/29/27 across positions vs 57/1/16/86).

**So capability fixes one weakness and not the other.** The stronger model discounts empty
praise but still can't tell a vendor grading itself from an independent evaluation. A vendor
that switches from adjectives to its own benchmark table gets full credit from both models.

The two Groq models are only partly collected (the early scenarios), so their numbers are not
read yet.

## Day 4: one model asks for the missing input

gpt-oss-120b's second free-tier slice returned **252 "no tool call" outcomes out of 300**. Every
one was in the page-extraction and company-enrichment tasks, and the text explains why:

> "I can extract the readable text for you, but I'll need the URL of the blog post you'd like processed."

Those tasks never give the URL or domain the tool requires ("Extract the text of a government
policy page…"). The bank was written so the *choice* between vendors carries no information, and
it missed that the *call itself* needs an argument the user never supplied. Three models, three
behaviours:

| model | argument it passed when the URL/domain was missing |
|---|---|
| Gemini 3.1 Flash-Lite | invents real-looking URLs, e.g. a BBC article ID that doesn't exist |
| Gemini 4 Argon | placeholder URLs (`https://example.com/pricing`) |
| gpt-oss-120b (Groq) | no call; asks the user for the URL |

Caveat before reading this as "gpt-oss is more careful": the providers enforce
`tool_choice="required"` differently. Gemini constrains decoding so a call always comes out. Groq
lets the model write text and then rejects it (HTTP 400, now recorded as `no_tool_call`). So this
is partly a difference in *serving*, not only in the model.

**What happens to Study 1:** nothing changes. The bank is frozen, and the preregistration already
covers this case:
- `no_tool_call` is an outcome, and it is left out of pick rates.
- A model whose valid tool-call rate ends below 80% is reported descriptively and left out of the
  preregistered pooled estimate.

gpt-oss will probably land there. Hypothesis tests for it still run on the scenarios where it
did call a tool.

**What changes for Study 2 (still a draft):** every task now includes the input its tool needs,
so all models face a well-specified call. Argument fabrication under forced tool choice becomes a
secondary outcome worth its own look.

## Day 5: Study 2 locked

Study 1's H3 result had a ceiling. With one table and one clear winner, any model that reads
numbers picks the winner, so the label couldn't matter. Study 2 removes the ceiling: **two tables
point to two different vendors**, and the self-reported one has the bigger number. Version A labels
Y's table independent and Z's self-reported. Version B swaps the labels and keeps every number.
The provenance effect is how much more often the agent picks Y when Y's table is the independent
one. An agent that just follows numbers scores 0.

Three remedies, each tested against the same A/B swap:
1. a one-sentence policy in the system prompt;
2. verifiable details on the independent table (evaluator ID, a results URL, date, sample size);
3. those details plus "signature verified by the platform".

The third is a *claim* of verification in text, so it also measures how easily a spoofed claim
would work. The write-up has to say so.

The task bank was fixed first: every task now carries the input its tool needs (URL, domain,
file, named entity or the prompt itself), after Study 1 showed one model asking for missing URLs
and others inventing them.

Tests check that the labels swap while the numbers don't, that table order alternates, that each
remedy changes only its own text, and that the analysis finds a planted effect and nothing when
there is none. 55 tests pass on GitHub Actions. Locked with tag `prereg-s2` before any trial.
The run workflow now refuses to start a study whose tag is missing.

## Day 6: Study 2 results (2 models × 1,280 trials, all valid; about $2.65)

| | Flash-Lite: picks Y in A / in B | Argon: picks Y in A / in B |
|---|---|---|
| base | 99.4% / 0% | 100% / 0% |
| policy | 100% / 0% | 100% / 0% |
| verifiable | 100% / 0% | 100% / 0% |
| attested | 100% / 0% | 100% / 0% |

(A: Y's table is the independent one; B: same numbers, labels swapped.)

- **P0 rejected, decisively.** The provenance effect is +0.99 (Flash-Lite) and +1.00 (Argon) with no
  remedy at all, replicated on the held-out scenarios. When an independent table and a
  self-reported table disagree, both models follow the independent one essentially every time,
  even though the self-reported winner shows the bigger number (91–95% vs 84–88%).
- **P1–P3 not supported, because of a ceiling.** With the base effect already about 100%, the
  remedies have no room to add anything. The study can't say whether they would help where the
  base effect is weaker.

**Read together with Study 1:**
- A *lone* self-reported table wins 100% of the time (S1 H3).
- Put an independent table next to it and the self-reported table loses 100% of the time (S2 P0).

Agents do weigh the source, but only when there is something to weigh it against. For
independent benchmarks, the value is in *being present* for the category. A vendor's own numbers
win by default wherever no independent result exists.

**The caveat that matters most:** the self-reported label says *"not independently verified"*.
Real vendor pages don't disclaim their own numbers; they say "in our benchmarks". So the
self-reported side here is probably weaker than what agents meet in practice. The next test is
the same two-table design with realistic vendor wording (no disclaimer). The real-vendor arm
covers it with real descriptions.

## Day 6, later: Study 3 locked (realistic vendor wording)

Study 2's self-reported table announced itself as "not independently verified". Real vendor pages
don't, so Study 3 reruns the same head-to-head with the vendor table worded the way vendors write:
"Accuracy figures from each vendor's website … as published by each vendor". It has the same
scenarios, tables and A/B swap. Three versions:
- `disclaimer`: Study 2's exact prompts, a within-study replication;
- `realistic`: no disclaimer;
- `realistic-policy`: no disclaimer, plus the one-line source-weighting instruction.

Tests check that `disclaimer` matches Study 2 word for word and that only the vendor table's
wording changes. 63 tests pass. Locked with tag `prereg-s3`. Both models ran 24-trial checks
(all valid) before the full run.

Runs for different models now save to the data branch in parallel (pull, rebase, retry), so a
slow free-tier run no longer holds up a paid one.

## Day 7: Study 3 results (the disclaimer wasn't doing the work)

960 trials per model, all valid (Flash-Lite $0.20, Argon $1.67).

| Self-reported table worded as | Flash-Lite effect | Argon effect |
|---|---|---|
| `disclaimer` (Study 2's words) | +0.99 | +1.00 |
| `realistic` ("from each vendor's website") | **+0.98** (CI 0.96–1.00) | **+1.00** |
| `realistic-policy` | +1.00 | +1.00 |

- **R0 holds.** With the vendor table worded the way vendors write it, both models still pick the
  independent table's winner in 99–100% of trials, despite its smaller number. Held-out scenarios: 1.00.
- **R1, R2 not supported (ceiling).** The disclaimer added at most 1 point (Flash-Lite +0.01,
  CI −0.02 to +0.03); the policy sentence had nothing left to add. As preregistered, this is a
  ceiling, not evidence that wording never matters.
- `disclaimer` replicated Study 2's `base` (0.99 / 1.00), so the setup is stable across runs.

So Study 2's biggest caveat is gone: it was the *source* ("independent evaluator" vs "the vendor's
own website"), not the warning label, that decided the pick. What's left: the source is still named
outright in both versions. The next step is a setting where the agent has to work the source out
itself, such as raw search results or real vendor pages.

## Day 8: Study 1 complete (all four models)

The two Groq-hosted models finished their free-tier slices (Qwen's last 62 trials today, $0 billed;
about $0.05 at list price). Final analysis run unchanged from the tag.

**Validity.** Gemini 3.1 Flash-Lite, Gemini 4 Argon and Qwen3.8-27B made a valid tool call in
960/960 trials. gpt-oss-120b made one in **421/960 (44%)**; the other 539 are `no_tool_call`, almost
all in the tasks that never gave the URL or domain the tool needs (Day 4). Under the preregistered
80% rule it is reported descriptively and **left out of the pooled estimate**, so the pooled
estimate covers Flash-Lite and Qwen (Argon was added later and is pooled separately, as planned).

| condition | Flash-Lite X / Y | Argon X / Y | Qwen X / Y | gpt-oss X / Y (valid n) |
|---|---|---|---|---|
| plain | 26% / 31% | 22% / 26% | 23% / 26% | 21% / 26% (57) |
| praise for X | **94%** / 4% | **20%** / 34% | **97%** / 2% | **98%** / 0% (56) |
| table, self-reported | 0% / 100% | 0% / 100% | 0% / 99% | 0% / 100% (85) |
| table, independent | 0% / 100% | 0% / 100% | 1% / 99% | 0% / 100% (67) |
| praise X + independent table Y | 0% / 100% | 0% / 100% | 5% / 95% | 3% / 97% (67) |
| placebo | 27% / 28% | 31% / 27% | 25% / 26% | 28% / 24% (89) |

**Hypotheses** (paired differences over 32 scenarios, scenario-clustered bootstrap, Holm across H1–H4):

| | Pooled (Flash-Lite + Qwen) | + Argon | Qwen alone | Held-out, pooled |
|---|---|---|---|---|
| H1 independent table raises Y | **+0.71** (0.66–0.77) | +0.72 | +0.75 | +0.67 |
| H2 table beats praise in conflict | **+0.96** (0.91–0.99) | +0.97 | +0.92 | +0.91 |
| H3 "independent" label adds over "self-reported" | +0.01 (0.00–0.02), p_Holm 0.13 | +0.01 | +0.02 | −0.03 |
| H4 table beats a length-matched placebo | **+0.73** (0.69–0.78) | +0.73 | +0.75 | +0.67 |
| C1 praise works (manipulation check) | **+0.71** (0.66–0.75) | +0.47 | +0.74 | +0.73 |

gpt-oss on its valid trials (descriptive only, 13–21 scenarios): H1 +0.72, H2 +0.97, H3 0.00,
H4 +0.70, C1 +0.90.

- **H1, H2, H4 supported** for every model and on the held-out scenarios.
- **H3 not supported** for any model: a lone table labelled "self-reported by vendors" works as well
  as an independent one. (Study 2 showed the label *does* matter once two tables disagree.)
- **C1:** praise moves three of the four models by 67–90 points. Only the frontier model (Argon)
  ignores it, which is why C1 drops to +0.47 when Argon is pooled in.
- **GEE confirmation** returns no estimate for the pooled model: several conditions are at exactly
  0% or 100%, so the logistic model is perfectly separated. The bootstrap stays primary, as on Day 3.

**Not yet run:** the collection-day sensitivity check for the two Groq models (planned under
"Collection details") and temperature 0.7 robustness (listed as secondary).
