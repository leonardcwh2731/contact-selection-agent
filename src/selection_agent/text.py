"""Small text helpers: tokenising and a negation-aware mention test.

The negation test exists because the same word means opposite things in two
client profiles. "We sell to independent agencies" wants agencies. "Must be a
brand, NOT an agency" refuses them. A plain substring test reads both as
"mentions agency" and gets the second one exactly backwards.
"""
from __future__ import annotations

import re
from typing import Iterable, Set

_SPLIT = re.compile(r"[^a-z0-9]+")

_STOP_WORDS = frozenset(
    "a an the and or of at for to in on with by from as is are was were be been "
    "inc llc ltd co corp company group global international new my our your their".split()
)

# Words that, shortly before a term, turn the mention into a refusal.
NEGATORS = (
    "not ", "never ", "no ", "avoid", "except", "rather than", "instead of",
    "exclude", "aren't", "isn't", " but not",
)
NEGATION_WINDOW = 60  # characters looked back from the term (production value)
_CLAUSE_BREAKS = (". ", "; ", "! ", "? ", "\n")


def lower_join(*parts: object) -> str:
    """Lower-case and join the non-empty parts with spaces."""
    return " ".join(str(p).lower() for p in parts if p)


def tokens(*parts: object) -> Set[str]:
    """Content tokens (3+ chars, no stop words, no pure digits) from free text."""
    out: Set[str] = set()
    for part in parts:
        if not part:
            continue
        for tok in _SPLIT.split(str(part).lower()):
            if len(tok) > 2 and tok not in _STOP_WORDS and not tok.isdigit():
                out.add(tok)
    return out


def mentioned_positively(text: str, term: str) -> bool:
    """True if ``term`` appears in ``text`` at least once without a negation before it.

    Every occurrence is checked, so one refused mention cannot hide a genuine
    positive one elsewhere. The look-back window stops at the previous clause
    break, so a "not" in an earlier sentence never negates a later one.
    """
    blob = text.lower()
    needle = term.lower()
    start = 0
    while True:
        idx = blob.find(needle, start)
        if idx < 0:
            return False
        window = blob[max(0, idx - NEGATION_WINDOW):idx]
        for brk in _CLAUSE_BREAKS:
            cut = window.rfind(brk)
            if cut >= 0:
                window = window[cut + len(brk):]
        if not any(neg in window for neg in NEGATORS):
            return True
        start = idx + len(needle)


def any_in(text: str, terms: Iterable[str]) -> str:
    """Return the first term found as a substring of ``text``, or an empty string."""
    for term in terms:
        if term in text:
            return term
    return ""
