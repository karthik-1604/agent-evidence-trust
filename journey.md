# Build log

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
