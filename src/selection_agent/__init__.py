"""Contact selection agent: deterministic tiering and ranking of dormant contacts."""
from __future__ import annotations

from .agent import PoolRanking, rank_pool, run, scan_order
from .buyer_fit import buyer_fit
from .evidence import Evidence, build_evidence, evidence_adjustment
from .models import ClientHistory, ClientProfile, Contact, Position, Signal
from .scoring import score_contact
from .strategies import IcpVerdict, icp_verdict, register_strategy
from .tiering import assign_ranks, assign_tier, has_business_opportunity

__all__ = [
    "ClientHistory", "ClientProfile", "Contact", "Evidence", "IcpVerdict", "PoolRanking",
    "Position", "Signal", "assign_ranks", "assign_tier", "build_evidence", "buyer_fit",
    "evidence_adjustment", "has_business_opportunity", "icp_verdict", "rank_pool",
    "register_strategy", "run", "scan_order", "score_contact",
]
