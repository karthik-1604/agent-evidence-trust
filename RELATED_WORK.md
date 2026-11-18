# Related work and what is new here

Checked 2026-11-18. The six closest papers were read from their arXiv HTML versions. Some long
papers were read only partly; claims marked † come from sections we did not read verbatim and
must be checked against the PDF before the paper is written.

## 1. Agents are swayed by what sellers write
| Paper | Setup | Finding | Outcome measure |
|---|---|---|---|
| **Advertising to Agents** (arXiv 2605.23916) | GPT-5.4-nano/mini (prereg.), 5 models exploratory; 2-tool registries; both orders | Stacked praise +43–44 pts; seller-written "verifiable" specs weighed no more than praise; first position +72 pts on identical listings; "Sponsored" label −26 to −34 pts (4 of 5 models) | Which tool is chosen |
| **Toolflation** (arXiv 2610.28454) | Seller agents rewrite listings over rounds; Claude Code and Codex as buyers; MCP tools; random order per question | Sellers inflate claims on their own; buyer task success falls from 89% to about 30% on one platform | **Real task success** (every tool run on every target) |
| **SafeGEO** (arXiv 2606.28356) | 3 open models; JSON-in-prompt, fixed order | GEO rewrites push flawed products into top-3 by up to +83.2 pp; best defense (evidence breakdown) recovers up to 39.2 pp but not the no-GEO baseline | Hidden reference labels |
| **BiasBusters** (arXiv 2510.00307) | 7 LLMs; functionally equivalent RapidAPI tools; cyclic rotations | Position and metadata bias; semantic match drives choice; filter-then-sample mitigation | Selection distribution only |
| **What Is Your AI Agent Buying?** (arXiv 2508.02630) | VLM shopping agents on screenshots; random positions | Agents reward platform "Overall Pick" badges and higher ratings, penalize "Sponsored" | Selection only |
| Cherep et al. (arXiv 2509.25609) | Consumer-choice experiments with agents | Prices, ratings and nudges move agent choices | Selection only |

## 2. Agents defer to credible-sounding sources
- **Who Do LLMs Trust?** (arXiv 2602.13568): answers labelled as coming from "human experts" sway
  four LLMs far more than the same answers from "other LLMs", **even when wrong** (odds ratio
  about 14 for switching toward an expert over a friend). The labels carry no evidence, only
  framing.
- SafeGEO's attack taxonomy includes *authority laundering* (seller content made to look
  independent) and *evidence padding* (benchmarks or ratings added without support). Both are
  measured as attacks, not as something an agent can be taught to detect.

## 3. Proposed remedies, mostly untested
- Toolflation proposes, without testing, that platforms show execution records of what each tool
  actually returns beside its description, so claims become checkable.†
- Advertising to Agents: "Fields are only as good as their content, so registries would also need
  to verify them; we did not test verification."
- Reputation-penalty design (arXiv 2607.28330): a platform-side penalty built from complaint
  signals. It disciplines sellers but shows buyers no evidence.
- Agent-side defenses (warning prompts, evidence breakdowns, filter-then-sample) help partly and
  never fully restore unmanipulated choice quality (SafeGEO, BiasBusters, Advertising to Agents).

## 4. Gap
No study we found shows agents **independent, third-party performance evidence** (a benchmark of
how each tool actually performed) and measures whether it overrides seller framing. None tests
whether agents can tell **genuine independent evidence from counterfeit "independent" evidence**.
And only one study (Toolflation) scores choices by **real task outcomes**, without an evidence condition.

## 5. This project's contribution
1. A controlled test of independent benchmark evidence against vendor framing in tool selection,
   including the conflict case (seller praises X, independent evidence favours Y), with list
   order fully counterbalanced and a length-matched placebo.
2. A test of the remedy proposed but untested in prior work: does showing measured performance
   evidence restore capability-aligned choices?
3. A counterfeit-evidence arm: do agents trust any table labelled "independent benchmark", or can
   they use provenance (method, sample size, date, verifiability) to tell real from fake?
4. A real arm scored by outcomes: real web search APIs, their own public descriptions, our own
   measured benchmark, and the actual task success of whichever tool the agent picked.

## To check before the paper is written
- Every † claim against the PDF.
- A forward-citation sweep of arXiv 2605.23916 and 2610.28454 (the field moves monthly).
- arXiv 2602.18914, 2505.11154, 2606.04769 and 2611.21577 (MCP description quality and
  manipulation), to place the work correctly.
