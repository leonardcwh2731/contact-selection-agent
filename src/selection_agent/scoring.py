"""The 100-point selection score.

Four dimensions in the operator's own priority order, then two adjustments:

==============  ======  =========================================================
Dimension       Max     Question it answers
==============  ======  =========================================================
ICP fit         40      Is this the kind of person the client sells to?
Relationship    30      Is there real, two-way history worth picking back up?
Network         20      Does their CV open doors into accounts we lack?
Signals         10      Is there a fresh hook that fits their job?
==============  ======  =========================================================

Adjustments: the buyer-fit penalty (vendors sink) and the learned evidence delta.
The total is clamped to 0-100 so a large penalty reads as a floor, not a rank.

Deterministic: no LLM, no network calls. The same row always gives the same
score, and every point carries a reason.
"""
from __future__ import annotations

from datetime import date
from typing import Optional, Tuple

from .buyer_fit import buyer_fit
from .evidence import Evidence, evidence_adjustment
from .models import ClientProfile, Contact, DimensionScore, ScoreResult
from .strategies import icp_verdict

# Dimension weights (production values).
W_ICP = 40
W_RELATIONSHIP = 30
W_NETWORK = 20
W_SIGNALS = 10

# ICP level multipliers (production values).
ICP_LEVEL_SHARE = {1: 1.0, 2: 0.85, 3: 0.70}

# Relationship sub-points (production values).
PTS_CLIENT_EVIDENCE = 12
PTS_REACTIVATION = {"high": 9, "medium": 5}
PTS_RICH_NARRATIVE = 5
PTS_SOME_NARRATIVE = 3
RICH_NARRATIVE_CHARS = 600
SOME_NARRATIVE_CHARS = 200
PTS_UNFINISHED = 3
PTS_FAVOURS = 3
CC_ONLY_PENALTY = 6

# Network sub-points (production values).
NETWORK_TIERS = ((4, 16), (2, 10), (1, 5))  # (distinct past companies, points)
BIG_NETWORK_CONNECTIONS = 500
PTS_BIG_NETWORK = 4

# Signal rules (production values).
SIGNAL_FRESH_DAYS = 90
MOVE_SIGNALS = frozenset({"job_change", "promotion", "new_role"})


def score_icp(contact: Contact, profile: ClientProfile) -> Tuple[float, str]:
    """ICP points from the client's own strategy. Non-ICP scores 0."""
    verdict = icp_verdict(contact, profile)
    if not verdict.icp:
        return 0, f"not ICP: {verdict.reason}"
    share = ICP_LEVEL_SHARE.get(verdict.level or 2, 0.8)
    return int(W_ICP * share), f"ICP level {verdict.level}: {verdict.reason}"


def has_client_evidence(contact: Contact) -> bool:
    """Billing, revenue or a delivered project: proof of a paying relationship."""
    return (contact.has_billing_relationship or contact.revenue_total > 0
            or contact.project_count > 0)


def score_relationship(contact: Contact) -> Tuple[float, str]:
    """How strong is the evidence of a real, personal working relationship?"""
    pts = 0
    bits = []
    if has_client_evidence(contact):
        pts += PTS_CLIENT_EVIDENCE
        bits.append("past paid or delivered work")
    rq = PTS_REACTIVATION.get(contact.reactivation_quality, 0)
    if rq:
        pts += rq
        bits.append(f"{contact.reactivation_quality} reactivation quality")
    n = len(contact.narrative.strip())
    if n >= RICH_NARRATIVE_CHARS:
        pts += PTS_RICH_NARRATIVE
        bits.append("rich conversation history")
    elif n >= SOME_NARRATIVE_CHARS:
        pts += PTS_SOME_NARRATIVE
        bits.append("some conversation history")
    if contact.unfinished_threads.strip():
        pts += PTS_UNFINISHED
        bits.append("unfinished threads")
    if contact.favors_and_referrals.strip():
        pts += PTS_FAVOURS
        bits.append("favours or referrals exchanged")
    if contact.sub_relationship_type == "cc-only":
        pts = max(0, pts - CC_ONLY_PENALTY)
        bits.append("cc-only, not the main correspondent")
    return min(pts, W_RELATIONSHIP), "; ".join(bits) or "thin relationship history"


def distinct_past_companies(contact: Contact) -> int:
    """Distinct employers on the CV. Three promotions at one company count once."""
    return len({p.company.strip().lower() for p in contact.past_positions if p.company.strip()})


def score_network(contact: Contact) -> Tuple[float, str]:
    """Reach into accounts we do not have yet, from distinct past companies."""
    n = distinct_past_companies(contact)
    pts, why = 0, "no past companies on file"
    for threshold, points in NETWORK_TIERS:
        if n >= threshold:
            pts, why = points, f"{n} distinct past compan{'y' if n == 1 else 'ies'}"
            break
    if contact.connection_count >= BIG_NETWORK_CONNECTIONS:
        pts += PTS_BIG_NETWORK
        why += f"; {BIG_NETWORK_CONNECTIONS}+ connections"
    return min(pts, W_NETWORK), why


def signal_fits(signal_functions: list, job_title: str) -> bool:
    """A hook fits when it names no function, or names one in the contact's title."""
    if not signal_functions:
        return True
    title = job_title.lower()
    return any(f.lower() in title for f in signal_functions)


def score_signals(contact: Contact, today: date) -> Tuple[float, str]:
    """Fresh hooks that speak to this person's job. Smallest weight by design."""
    if not contact.signals:
        return 0, "no signals"
    live = []
    for s in contact.signals:
        try:
            age = (today - date.fromisoformat(s.detected_at[:10])).days
        except ValueError:
            age = 0  # undatable: keep it, the fit test still applies
        if age <= SIGNAL_FRESH_DAYS and signal_fits(s.functions, contact.job_title):
            live.append(s)
    if not live:
        return 0, f"{len(contact.signals)} signal(s), none fresh and job-relevant"
    moves = sorted({s.type for s in live} & MOVE_SIGNALS)
    if moves:
        return W_SIGNALS, f"recent move ({', '.join(moves)})"
    if len(live) >= 3:
        return 8, f"{len(live)} live job-relevant signals"
    return 5, f"{len(live)} live job-relevant signal(s)"


def score_contact(
    contact: Contact,
    profile: ClientProfile,
    today: date,
    evidence: Optional[Evidence] = None,
    apply_buyer_fit: bool = True,
) -> ScoreResult:
    """Score one contact. Never raises: an error returns an unscored result.

    ``apply_buyer_fit=False`` exists only to measure what the gate changes.
    """
    try:
        dims = {}
        for key, (pts, why), cap in (
            ("icp", score_icp(contact, profile), W_ICP),
            ("history", score_relationship(contact), W_RELATIONSHIP),
            ("network", score_network(contact), W_NETWORK),
            ("signals", score_signals(contact, today), W_SIGNALS),
        ):
            dims[key] = DimensionScore(pts, cap, why)
        total = sum(d.points for d in dims.values())

        if apply_buyer_fit:
            penalty, why = buyer_fit(contact, profile)
            if penalty:
                dims["buyer_fit"] = DimensionScore(-penalty, 0, why)
                total -= penalty
        if evidence is not None:
            delta, why = evidence_adjustment(contact, evidence)
            if delta:
                dims["evidence"] = DimensionScore(delta, 0, why)
                total += delta

        score = int(round(max(0.0, min(100.0, total))))
        return ScoreResult(contact.id, score, dims)
    except Exception as exc:  # noqa: BLE001 - one bad row must not stop the run
        return ScoreResult(contact.id, None, {}, error=f"{type(exc).__name__}: {exc}")
