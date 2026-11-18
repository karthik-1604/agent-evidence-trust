"""Draft one question per release, validate it deterministically, then apply the keep-gate.

Authoring model and keep-gate model come from different model families on purpose.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import llm
from .config import MAX_RELEASE_CHARS
from .newswire import Release
from .normalize import contains_answer, norm

AUTHOR_SYSTEM = (
    "You write questions for a benchmark that tests whether web search engines have indexed a "
    "specific new press release. Reply with a single JSON object and nothing else."
)

AUTHOR_PROMPT = """Press release (published {published} UTC):
TITLE: {title}
TEXT:
{text}

Write ONE question whose answer is a single short fact stated explicitly in this release.

Rules:
1. The answer is short: a number, money amount, person, organization, date, or place.
2. The fact must be NEW in this release (e.g. the amount raised, the new hire, the acquired company,
   the launch date). Never use background facts likely to appear in older pages: headquarters,
   founding year, ticker, CEO name from the "About" section, or boilerplate.
3. The question is self-contained: it names the company and enough context that exactly one answer
   is correct, and it does NOT contain the answer.
4. Write the question the way a person would type it to a search engine or an assistant.
5. Set "skip": true if the release is not in English, is a law-firm investor alert or class-action
   notice, is a routine fund/stock notice, or has no concrete new fact.

JSON fields:
{{"skip": bool, "skip_reason": str, "question": str, "gold_answer": str,
  "aliases": [other ways the answer may be written], "answer_type":
  "number"|"money"|"person"|"organization"|"date"|"place"|"other",
  "company": str, "evidence_sentence": "the exact sentence from the release that states the answer"}}"""

GATE_PROMPT = """Answer from your own knowledge only. You have no search tool.
Reply with only the answer in a few words, or "unknown" if you do not know.

Question: {question}"""

ANSWER_TYPES = {"number", "money", "person", "organization", "date", "place", "other"}

# Preference order for automatic model choice (first regex with an available match wins).
# Author: a stable, versioned Flash model (not the newest preview-era release, which timed out in
# the first pilot). Override with SFB_AUTHOR_MODEL.
AUTHOR_PREFS = [r"gemini-2\.5-flash", r"gemini-\d+(?:\.\d+)?-flash"]
# Gate: a different family from the author. gpt-oss is a reasoning model, so it gets low reasoning
# effort and enough tokens to finish thinking (see keep_gate).
GATE_PREFS = [r"openai/gpt-oss-120b", r"qwen/qwen3[\d.]*-\d+b", r"llama-\d+(?:\.\d+)?-70b.*"]


@dataclass
class Draft:
    ok: bool
    reason: str
    fields: dict


def resolve_models() -> dict:
    return {
        "author": ("gemini", llm.pick_model("gemini", "SFB_AUTHOR_MODEL", AUTHOR_PREFS)),
        "gate": ("groq", llm.pick_model("groq", "SFB_GATE_MODEL", GATE_PREFS)),
    }


def validate(d: dict, release: Release) -> str | None:
    """Return a rejection reason, or None if the draft is usable."""
    if d.get("skip"):
        return f"model_skip: {str(d.get('skip_reason') or '')[:120]}"
    q, gold = (d.get("question") or "").strip(), (d.get("gold_answer") or "").strip()
    aliases = [a for a in d.get("aliases") or [] if isinstance(a, str) and a.strip()]
    evidence = (d.get("evidence_sentence") or "").strip()
    if not (30 <= len(q) <= 300):
        return "question_length"
    if not gold or len(gold) > 80:
        return "gold_length"
    if d.get("answer_type") not in ANSWER_TYPES:
        return "answer_type"
    if contains_answer(q, gold, aliases):
        return "question_leaks_answer"
    if not contains_answer(release.text, gold, aliases):
        return "answer_not_in_release"
    if evidence and norm(evidence) not in norm(release.text):
        return "evidence_not_verbatim"
    return None


def draft_question(release: Release, model: tuple[str, str]) -> Draft:
    provider, name = model
    prompt = AUTHOR_PROMPT.format(
        published=release.published_at.strftime("%Y-%m-%d %H:%M"),
        title=release.title,
        text=release.text[:MAX_RELEASE_CHARS],
    )
    raw = llm.chat(provider, name, [{"role": "system", "content": AUTHOR_SYSTEM},
                                     {"role": "user", "content": prompt}],
                   json_mode=True, max_tokens=4096)
    try:
        d = llm.parse_json(raw)
    except ValueError:
        return Draft(False, "unparseable_json", {"raw": raw[:500]})
    reason = validate(d, release)
    return Draft(reason is None, reason or "", d)


def keep_gate(question: str, gold: str, aliases: list[str], model: tuple[str, str]) -> dict:
    """passed=True means the model could NOT answer without search, so the question is kept."""
    provider, name = model
    extra = {"reasoning_effort": "low"} if "gpt-oss" in name else None
    # Empty content raises in llm.chat, so a failed call can never count as "passed".
    answer = llm.chat(provider, name, [{"role": "user", "content": GATE_PROMPT.format(question=question)}],
                      max_tokens=1024, extra=extra).strip()
    return {"model": name, "closed_book_answer": answer, "passed": not contains_answer(answer, gold, aliases)}
