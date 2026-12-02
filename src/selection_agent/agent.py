"""The selection agent: tier, score and order one client's contact pool.

It orders; it never decides. Nothing is filtered out by the score, nothing is
suggested automatically. The operator still picks the three contacts. The agent
only makes sure the ones worth a look are on page one.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from .evidence import Evidence, build_evidence
from .models import ClientHistory, ClientProfile, Contact, RankedContact, ScoreResult
from .scoring import score_contact
from .store import SelectionStore
from .tiering import RANKED_TIERS, assign_ranks, assign_tier


@dataclass
class PoolRanking:
    """Everything one run produces for one client."""

    client_id: str
    all_contacts: List[RankedContact]  # every contact, with tier and rank
    scan_list: List[RankedContact]  # the eligible pool, in the order to review it
    evidence: Evidence


def scan_order(items: List[RankedContact]) -> List[RankedContact]:
    """Scored contacts first (highest score first), then unscored in rank order.

    A 0-100 score and a 1..N rank are different scales, so they are never
    interleaved: an unscored contact keeps its previous place inside its own block.
    """
    scored = [r for r in items if r.result.score is not None]
    unscored = [r for r in items if r.result.score is None]
    scored.sort(key=lambda r: (-(r.result.score or 0), r.rank or 10**9, r.contact.id))
    unscored.sort(key=lambda r: (r.rank or 10**9, r.contact.id))
    return scored + unscored


def rank_pool(
    contacts: List[Contact],
    profile: ClientProfile,
    history: ClientHistory,
    today: date,
    apply_buyer_fit: bool = True,
    use_evidence: bool = True,
    precomputed: Optional[Dict[str, ScoreResult]] = None,
) -> PoolRanking:
    """Tier every contact, score the reachable ones, and build the scan list.

    Contacts already delivered to the client sit in a suggestion cooldown, so
    they stay out of the scan list. They still teach the evidence layer.
    ``precomputed`` lets a caller inject results (tests, partial reruns).
    """
    roster = {c.id: c for c in contacts}
    evidence = build_evidence(profile.client_id, history, roster)

    tiers: Dict[str, str] = {}
    reasons: Dict[str, str] = {}
    results: Dict[str, ScoreResult] = {}
    for c in contacts:
        tiers[c.id], reasons[c.id] = assign_tier(c, profile, today)
        if precomputed and c.id in precomputed:
            results[c.id] = precomputed[c.id]
        elif tiers[c.id] in RANKED_TIERS:
            results[c.id] = score_contact(
                c, profile, today,
                evidence=evidence if use_evidence else None,
                apply_buyer_fit=apply_buyer_fit,
            )
        else:
            results[c.id] = ScoreResult(c.id, None, {}, error=f"tier {tiers[c.id]} is not ranked")

    order_key = {cid: float(r.score) if r.score is not None else -1.0 for cid, r in results.items()}
    ranks = assign_ranks(tiers, order_key)

    everyone = [
        RankedContact(roster[cid], tiers[cid], reasons[cid], ranks[cid], results[cid])
        for cid in roster
    ]
    cooldown = set(history.delivered_ids)
    pool = [r for r in everyone if r.tier in RANKED_TIERS and r.contact.id not in cooldown]
    return PoolRanking(profile.client_id, everyone, scan_order(pool), evidence)


def run(store: SelectionStore, client_id: str, today: date) -> PoolRanking:
    """Load one client from ``store``, rank the pool and save the scores."""
    ranking = rank_pool(
        store.contacts(client_id), store.profile(client_id), store.history(client_id), today
    )
    store.save_scores(client_id, ranking.all_contacts)
    return ranking
