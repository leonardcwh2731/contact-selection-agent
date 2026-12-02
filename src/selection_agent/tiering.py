"""Deterministic A-E tiering and a gapless A -> B -> C rank.

Precedence, top down:

* **E** - do not contact. Decided first, so it wins over everything below.
* **D** - the email is not verified, so the contact is unreachable.
* **C** - reachable, but not a fit for the client's ICP (a connector).
* **A** - an ICP fit with client evidence (billing, revenue or a delivered
  project) and a conversation within the last six months.
* **B** - any other ICP fit: no client evidence yet, or a past client who has
  been silent for more than six months.

Client evidence belongs to the company where it was earned. If the contact has
since moved to another company, that evidence does not make them a client there.
A contact with no interaction date at all is not demoted on an unknown.

D and E get no rank. A, B and C share one continuous rank with no gaps, so
"the top 100" always means 100 reachable contacts.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, Iterable, List, Optional, Tuple

from .models import ClientProfile, Contact
from .strategies import icp_verdict

TIER_ORDER = ("A", "B", "C", "D", "E")
RANKED_TIERS = ("A", "B", "C")

# A client counts as active while the last conversation is this recent.
CLIENT_ACTIVE_DAYS = 183


def _norm_company(name: str) -> str:
    return " ".join((name or "").lower().split())


def client_evidence(contact: Contact) -> Tuple[bool, str]:
    """Is there proof this person's company paid the client? Returns (bool, reason)."""
    now, then = _norm_company(contact.company_name), _norm_company(contact.last_touch_company)
    if now and then and now != then:
        return False, f"evidence was earned at {contact.last_touch_company}, not this company"
    if contact.has_billing_relationship:
        return True, "billing relationship"
    if contact.revenue_total > 0:
        return True, "confirmed revenue"
    if contact.project_count > 0:
        return True, "delivered project"
    return False, "no client evidence yet"


def days_silent(contact: Contact, today: date) -> Optional[int]:
    """Days since the last interaction, or None when there is no usable date."""
    raw = (contact.last_interaction_date or "")[:10]
    if not raw:
        return None
    try:
        return (today - date.fromisoformat(raw)).days
    except ValueError:
        return None


def assign_tier(
    contact: Contact, profile: ClientProfile, today: Optional[date] = None
) -> Tuple[str, str]:
    """Return (tier, reason) for one contact. Pure and deterministic for a given ``today``."""
    if contact.do_not_contact:
        return "E", "do not contact"
    if contact.email_status != "verified":
        return "D", f"unreachable (email {contact.email_status or 'unknown'})"

    verdict = icp_verdict(contact, profile)
    if not verdict.icp:
        return "C", f"not ICP, connector ({verdict.reason})"

    ok, why = client_evidence(contact)
    if not ok:
        return "B", f"ICP, {why} ({verdict.reason})"

    days = days_silent(contact, today or date.today())
    if days is not None and days > CLIENT_ACTIVE_DAYS:
        return "B", f"past client: ICP with {why}, silent {days} days"
    return "A", f"ICP client: {why} ({verdict.reason})"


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
