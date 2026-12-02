"""Plain data types shared by every module.

Contacts are deliberately flat: every field is something an upstream pipeline
(inbox mining, enrichment, extraction) already wrote. The selection agent only
reads them, so a ranking that looks wrong can always be explained from the row.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# Relationship buckets written by extraction.
CLIENT = "client"
PROSPECT = "prospect"
CONNECTOR = "connector"

# How the conversation history looks, as labelled by extraction.
SHAPE_TWO_WAY = "two_way"
SHAPE_VENDOR = "vendor_serves_client"
SHAPE_NEWSLETTER = "newsletter"
SHAPE_COLD = "cold_one_sided"


@dataclass
class Position:
    """One past role on a contact's CV."""

    company: str
    title: str = ""
    start_year: Optional[int] = None
    end_year: Optional[int] = None


@dataclass
class Signal:
    """A dated reason to reach out (job change, post, company news, hiring)."""

    type: str
    detected_at: str  # ISO date
    summary: str = ""
    functions: List[str] = field(default_factory=list)  # e.g. ["marketing", "creative"]


@dataclass
class Contact:
    """One dormant contact belonging to one client."""

    id: str
    client_id: str
    full_name: str
    email: str
    job_title: str = ""
    company_name: str = ""
    company_description: str = ""
    company_type: str = ""  # "B2B" / "B2C" / ""
    company_staff_count: Optional[int] = None
    relationship_type: str = CONNECTOR
    sub_relationship_type: str = ""
    engagement_shape: str = SHAPE_TWO_WAY
    do_not_contact: bool = False
    email_status: str = "verified"
    has_billing_relationship: bool = False
    revenue_total: float = 0.0
    project_count: int = 0  # delivered projects
    last_interaction_date: str = ""  # ISO date of the last two-way contact
    last_touch_company: str = ""  # company the contact was at during that contact
    reactivation_quality: str = "low"  # high / medium / low
    strategic_value_type: str = ""
    narrative: str = ""
    unfinished_threads: str = ""
    favors_and_referrals: str = ""
    past_positions: List[Position] = field(default_factory=list)
    connection_count: int = 0
    signals: List[Signal] = field(default_factory=list)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> Contact:
        """Build a Contact from a JSON-shaped dict (fixtures, SQLite rows)."""
        data = dict(raw)
        data["past_positions"] = [Position(**p) for p in data.get("past_positions") or []]
        data["signals"] = [Signal(**s) for s in data.get("signals") or []]
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class ClientProfile:
    """What one client says a good contact looks like, in their own words."""

    client_id: str
    name: str
    strategy: str = "generic"  # key into the strategy registry
    ideal_company_profile: str = ""
    target_contact_profile: str = ""
    anti_icp: str = ""
    industry_context: str = ""
    staff_min: Optional[int] = None
    staff_max: Optional[int] = None

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> ClientProfile:
        """Build a ClientProfile from a JSON-shaped dict."""
        known = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in raw.items() if k in known})


@dataclass
class ClientHistory:
    """What the client did with past suggestions. Ids only, no message content."""

    delivered_ids: List[str] = field(default_factory=list)  # suggestions that reached an inbox
    reached_out_ids: List[str] = field(default_factory=list)  # the client then emailed them
    bad_contact_ids: List[str] = field(default_factory=list)  # the client reported them as bad


@dataclass
class DimensionScore:
    """One part of the score with the reason behind it."""

    points: float
    max_points: float
    reason: str


@dataclass
class ScoreResult:
    """The full, explainable score for one contact."""

    contact_id: str
    score: Optional[int]
    dimensions: Dict[str, DimensionScore] = field(default_factory=dict)
    error: str = ""

    @property
    def summary(self) -> str:
        """One-line breakdown for a card or a log line."""
        if self.score is None:
            return f"unscored ({self.error})" if self.error else "unscored"
        parts = []
        for key, dim in self.dimensions.items():
            if dim.max_points:
                parts.append(f"{key} {dim.points:g}/{dim.max_points:g}")
            elif dim.points:
                parts.append(f"{key} {dim.points:+g}")
        return " · ".join(parts)


@dataclass
class RankedContact:
    """A contact with its tier, gapless rank and selection score."""

    contact: Contact
    tier: str
    tier_reason: str
    rank: Optional[int]
    result: ScoreResult
