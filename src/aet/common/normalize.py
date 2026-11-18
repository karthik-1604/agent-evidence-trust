"""Text normalization and deterministic answer matching.

Used by the authoring validator, the keep-gate and (later) the answer_recall@k metric, so all
three agree on what "the answer appears in this text" means.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit

_SCALE = {
    "thousand": 1e3, "k": 1e3,
    "million": 1e6, "mn": 1e6, "m": 1e6, "mm": 1e6,
    "billion": 1e9, "bn": 1e9, "b": 1e9,
    "trillion": 1e12, "tn": 1e12, "t": 1e12,
}
_SCALE_WORD = {1e3: "thousand", 1e6: "million", 1e9: "billion", 1e12: "trillion"}
_SCALE_ABBR = {1e3: "k", 1e6: "m", 1e9: "b", 1e12: "t"}
_NUM_SCALE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(thousand|million|billion|trillion|mn|mm|bn|tn|k|m|b|t)\b")


def norm(text: str) -> str:
    """Lowercase, unify unicode, drop thousands separators and currency symbols, keep decimals."""
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)          # 1,000,000 -> 1000000
    t = t.replace("%", " percent ")
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)          # keep only decimal points
    t = re.sub(r"[^0-9a-z.\s]", " ", t)                 # drop $, punctuation, quotes
    return re.sub(r"\s+", " ", t).strip()


def _fmt(x: float) -> str:
    r = round(x)
    if abs(x - r) < 1e-6 * max(1.0, abs(x)):
        return str(int(r))
    return f"{x:.6g}"


def numeric_variants(answer: str) -> set[str]:
    """'$40 million' -> {'40 million', '40m', '40 mn', '40000000', ...}, all normalized."""
    out: set[str] = set()
    for num, unit in _NUM_SCALE_RE.findall(norm(answer)):
        value = float(num) * _SCALE[unit]
        out.add(_fmt(value))
        for scale in (1e3, 1e6, 1e9, 1e12):
            if value >= scale:
                mant = _fmt(value / scale)
                word, abbr = _SCALE_WORD[scale], _SCALE_ABBR[scale]
                out.update({f"{mant} {word}", f"{mant}{abbr}", f"{mant} {abbr}"})
                if scale == 1e6:
                    out.update({f"{mant} mn", f"{mant}mn"})
                if scale == 1e9:
                    out.update({f"{mant} bn", f"{mant}bn"})
    return {norm(v) for v in out if v}


def answer_forms(gold: str, aliases: list[str] | None = None) -> set[str]:
    forms = {norm(gold)} | {norm(a) for a in (aliases or [])}
    for f in list(forms):
        forms |= numeric_variants(f)
    return {f for f in forms if f}


def contains_answer(text: str, gold: str, aliases: list[str] | None = None) -> bool:
    """True if any accepted form of the answer appears in text as a whole-token match."""
    hay = f" {norm(text)} "
    return any(f" {form} " in hay for form in answer_forms(gold, aliases))


def url_key(url: str) -> str:
    """Comparable form of a URL: host without www, path without trailing slash, no query/fragment."""
    parts = urlsplit((url or "").strip())
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/").lower()
    return f"{host}{path}"
