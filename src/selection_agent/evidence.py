"""Learn what kind of contact this client actually acts on.

Three histories, graded differently:

* **Reached out** - the client emailed a suggested contact. The strongest
  positive signal there is.
* **Suggested, not reached** - a small nudge down, and only for clients who act
  on most suggestions. For a client who rarely reaches out, silence says
  something about their week, not about the contact.
* **Bad-contact report** - the client said "not this kind of person". A hard
  negative.

Everyone named in these histories is already out of the pool (in cooldown or
marked do-not-contact), so re-scoring them changes nothing. The value is in
learning the *kind* of contact - words in the job title and company - and
applying it to contacts nobody has suggested yet.

Thin histories degrade to silence, never to noise: every rule needs a minimum
sample, and everything fails to a 0.0 adjustment.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Set, Tuple

from .models import ClientHistory, Contact
from .text import tokens

# Learning thresholds and sizes (production values, except MIN_TOKEN_SUPPORT).
MIN_POSITIVE_CONTACTS = 8  # reached-out contacts needed before the positive pattern speaks
MIN_REACH_RATE = 0.25  # below this, "not reached" carries no information
MIN_TOKEN_SUPPORT = 3  # example value (production uses 2); 3 keeps fixture name-words quiet
MAX_AFFINITY_BONUS = 12.0
MAX_BAD_PATTERN_PENALTY = 14.0
UNREACHED_PENALTY = 3.0

# Ordinary role vocabulary. A bad-contact set is small, so any common job word
# looks "significant" in it. These words never become a negative pattern, or the
# agent would learn to bury the client's most common buyer title.
GENERIC_ROLE_WORDS = frozenset(
    "founder cofounder owner partner president ceo cto coo cmo chief officer executive "
    "director manager head lead senior junior vice principal associate assistant "
    "specialist strategist consultant coordinator producer analyst advisor marketing "
    "sales business development operations creative design content strategy brand".split()
)


@dataclass
class Evidence:
    """The learned profile for one client."""

    client_id: str
    positive_tokens: Dict[str, float] = field(default_factory=dict)
    negative_tokens: Dict[str, float] = field(default_factory=dict)
    delivered_ids: Set[str] = field(default_factory=set)
    reached_ids: Set[str] = field(default_factory=set)
    reach_rate: float = 0.0
    trusted: bool = False  # positive pattern has enough support
    penalise_unreached: bool = False

    def stats(self) -> Dict[str, object]:
        """Counts for a report line."""
        return {
            "delivered": len(self.delivered_ids),
            "reached_out": len(self.reached_ids),
            "reach_rate": round(self.reach_rate, 2),
            "trusted": self.trusted,
            "penalise_unreached": self.penalise_unreached,
            "positive_tokens": len(self.positive_tokens),
            "negative_tokens": len(self.negative_tokens),
        }


def describing_tokens(contact: Contact) -> Set[str]:
    """Job title and company only: what a reach-out actually endorses."""
    return tokens(contact.job_title, contact.company_name)


def lexicon(contacts: Iterable[Contact]) -> Dict[str, float]:
    """token -> weight (0-1) from document frequency, log-damped, min support applied."""
    rows: List[Contact] = list(contacts)
    if not rows:
        return {}
    df: Counter = Counter()
    for c in rows:
        df.update(describing_tokens(c))
    n = max(len(rows), 2)
    return {
        tok: min(1.0, math.log1p(cnt) / math.log1p(n))
        for tok, cnt in df.items()
        if cnt >= MIN_TOKEN_SUPPORT
    }


def build_evidence(client_id: str, history: ClientHistory, roster: Dict[str, Contact]) -> Evidence:
    """Learn one client's taste from their own history. Never pooled across clients.

    ``roster`` maps contact id -> Contact and must include the historical
    contacts (they carry the job titles and companies we learn from).
    """
    ev = Evidence(client_id=client_id)
    delivered = set(history.delivered_ids)
    reached = set(history.reached_out_ids)
    bad = set(history.bad_contact_ids)
    ev.delivered_ids, ev.reached_ids = delivered, reached
    ev.reach_rate = len(delivered & reached) / len(delivered) if delivered else 0.0

    pos_rows = [roster[i] for i in reached if i in roster]
    neg_rows = [roster[i] for i in bad if i in roster]
    ev.trusted = len(pos_rows) >= MIN_POSITIVE_CONTACTS
    ev.penalise_unreached = ev.trusted and ev.reach_rate >= MIN_REACH_RATE

    if ev.trusted:
        ev.positive_tokens = lexicon(pos_rows)
    negative = lexicon(neg_rows)
    # A token with any positive support is not a "bad" pattern, and generic role
    # words never are. Comparing weights instead would get this backwards: the
    # small bad set inflates every common word.
    ev.negative_tokens = {
        t: w for t, w in negative.items()
        if t not in ev.positive_tokens and t not in GENERIC_ROLE_WORDS
    }
    return ev


def _strongest(toks: Set[str], weights: Dict[str, float]) -> Tuple[float, List[str]]:
    hits = sorted(((weights[t], t) for t in toks if t in weights), reverse=True)[:4]
    if not hits:
        return 0.0, []
    return sum(w for w, _ in hits) / len(hits), [t for _, t in hits[:3]]


def evidence_adjustment(contact: Contact, ev: Evidence) -> Tuple[float, str]:
    """(delta_points, reason) for one contact. (0.0, "") when nothing is trustworthy."""
    toks = describing_tokens(contact)
    delta = 0.0
    reasons: List[str] = []

    strength, words = _strongest(toks, ev.positive_tokens)
    if words:
        delta += MAX_AFFINITY_BONUS * min(1.0, strength)
        reasons.append(f"looks like contacts the client emails ({', '.join(words)})")

    strength, words = _strongest(toks, ev.negative_tokens)
    if words:
        delta -= MAX_BAD_PATTERN_PENALTY * min(1.0, strength)
        reasons.append(f"matches a reported-bad pattern ({', '.join(words)})")

    if (ev.penalise_unreached and contact.id in ev.delivered_ids
            and contact.id not in ev.reached_ids):
        delta -= UNREACHED_PENALTY
        reasons.append("suggested before, not reached out")

    return round(delta, 2), "; ".join(reasons)
