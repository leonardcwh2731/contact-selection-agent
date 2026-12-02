"""Deterministic A-E tiering and a gapless A -> B -> C rank.

Precedence, top down:

* **E** - do-not-contact, or a connector with no business opportunity.
* **D** - the email is not verified, so the contact is unreachable.
* **A** - a client or prospect that fits the client's ICP.
* **B** - a past client that does not fit the ICP.
* **C** - a prospect that does not fit the ICP, or a connector with a business
  opportunity.

An ICP fit is checked before the "no business opportunity" test, so an ICP
contact never lands in E. D and E get no rank. A, B and C share one continuous
rank with no gaps, so "the top 100" always means 100 reachable contacts.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

from .models import CLIENT, PROSPECT, ClientProfile, Contact
from .strategies import icp_verdict

TIER_ORDER = ("A", "B", "C", "D", "E")
RANKED_TIERS = ("A", "B", "C")

# Words in strategic_value_type that describe a real opening (production values).
OPPORTUNITY_WORDS = ("connector", "partner", "buyer", "referral", "deal", "advisor",
                     "mentor", "reactivation")


def has_business_opportunity(contact: Contact) -> Tuple[bool, str]:
    """Does a connector carry any reason to reconnect? Returns (bool, reason)."""
    if contact.reactivation_quality in ("high", "medium"):
        return True, f"{contact.reactivation_quality} reactivation quality"
    svt = contact.strategic_value_type.lower()
    for word in OPPORTUNITY_WORDS:
        if word in svt:
            return True, f"strategic value: {word}"
    if contact.favors_and_referrals.strip():
        return True, "favours or referrals exchanged"
    if contact.unfinished_threads.strip():
        return True, "unfinished threads"
    return False, "no business opportunity"


def assign_tier(contact: Contact, profile: ClientProfile) -> Tuple[str, str]:
    """Return (tier, reason) for one contact. Pure and deterministic."""
    if contact.do_not_contact:
        return "E", "do not contact"
    if contact.email_status != "verified":
        return "D", f"unreachable (email {contact.email_status or 'unknown'})"

    verdict = icp_verdict(contact, profile)
    rel = contact.relationship_type
    if verdict.icp and rel in (CLIENT, PROSPECT):
        return "A", f"ICP {rel}: {verdict.reason}"
    if rel == CLIENT:
        return "B", f"past client, not ICP ({verdict.reason})"
    if rel == PROSPECT:
        return "C", f"prospect, not ICP ({verdict.reason})"
    if verdict.icp:
        return "C", f"ICP connector: {verdict.reason}"  # an ICP fit never lands in E

    ok, why = has_business_opportunity(contact)
    if ok:
        return "C", f"connector with opportunity ({why})"
    return "E", f"connector, {why}"


def assign_ranks(
    tiers: Dict[str, str], order_key: Dict[str, float]
) -> Dict[str, Optional[int]]:
    """Gapless 1..N rank across tiers A, B, C; D and E get None.

    ``order_key`` sorts contacts inside a tier (higher first). Ties break on the
    contact id so the rank is reproducible.
    """
    ranked: List[Tuple[int, float, str]] = []
    for cid, tier in tiers.items():
        if tier in RANKED_TIERS:
            ranked.append((RANKED_TIERS.index(tier), -order_key.get(cid, 0.0), cid))
    ranked.sort()
    out: Dict[str, Optional[int]] = {cid: None for cid in tiers}
    for pos, (_, _, cid) in enumerate(ranked, start=1):
        out[cid] = pos
    return out


def tier_counts(tiers: Iterable[str]) -> Dict[str, int]:
    """Count contacts per tier, in A-E order."""
    counts = {t: 0 for t in TIER_ORDER}
    for t in tiers:
        counts[t] = counts.get(t, 0) + 1
    return counts
