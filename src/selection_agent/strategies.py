"""Per-client ICP strategies, behind a small registry.

Every client defines a good contact differently, so "is this contact our ICP?"
is a plug-in, not a branch in the scorer. Tiering and scoring both call
:func:`icp_verdict`, so the two can never disagree about who is ICP.

Two fictional example clients ship here:

* ``brand_side`` sells video work to mid-market consumer brands and refuses
  agencies (an agency is a competitor or a middleman for them).
* ``agency_side`` sells services TO creative and PR agencies, so for this client
  "agency" is the buyer, not a demerit.

A client with no registered strategy falls back to :func:`generic_strategy`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, Optional

from .models import ClientProfile, Contact
from .text import any_in, lower_join, tokens


@dataclass
class IcpVerdict:
    """Whether a contact fits the client's ICP, how strongly, and why."""

    icp: bool
    level: Optional[int]  # 1 = direct function leader, 2 = generalist exec, 3 = outlier fit
    reason: str


IcpStrategy = Callable[[Contact, ClientProfile], IcpVerdict]

_REGISTRY: Dict[str, IcpStrategy] = {}


def register_strategy(name: str) -> Callable[[IcpStrategy], IcpStrategy]:
    """Decorator that registers an ICP strategy under ``name``."""

    def wrap(fn: IcpStrategy) -> IcpStrategy:
        _REGISTRY[name] = fn
        return fn

    return wrap


def get_strategy(name: str) -> IcpStrategy:
    """Return the strategy registered as ``name``, or the generic fallback."""
    return _REGISTRY.get(name, generic_strategy)


def registered_strategies() -> list:
    """Names of every registered strategy."""
    return sorted(_REGISTRY)


def icp_verdict(contact: Contact, profile: ClientProfile) -> IcpVerdict:
    """The single entry point every caller uses to judge ICP fit."""
    try:
        return get_strategy(profile.strategy)(contact, profile)
    except Exception as exc:  # noqa: BLE001 - a broken strategy must not break ranking
        return IcpVerdict(False, None, f"strategy error: {type(exc).__name__}")


# Role vocabulary for the two fictional client archetypes (example values).
LEADER_WORDS = ("chief", "head of", "vp", "vice president", "director", "lead")
EXEC_WORDS = ("ceo", "founder", "co-founder", "president", "owner", "managing director",
              "general manager", "principal")
CREATIVE_MARKETING_WORDS = ("marketing", "brand", "creative", "content", "digital",
                            "social", "communications", "growth")
AGENCY_WORDS = ("agency", "public relations", "pr firm", "creative studio", "communications firm")
_KIND_LABEL = {"agency": "an agency", "public relations": "a PR firm", "pr firm": "a PR firm",
               "creative studio": "a creative studio", "communications firm": "a comms firm"}


def _is_function_leader(title: str) -> bool:
    return bool(any_in(title, LEADER_WORDS) and any_in(title, CREATIVE_MARKETING_WORDS))


def _in_band(staff: Optional[int], lo: Optional[int], hi: Optional[int]) -> Optional[bool]:
    """True/False when the headcount is known and a band exists, None otherwise."""
    if staff is None or (lo is None and hi is None):
        return None
    if lo is not None and staff < lo:
        return False
    if hi is not None and staff >= hi:
        return False
    return True


@register_strategy("brand_side")
def brand_side_strategy(contact: Contact, profile: ClientProfile) -> IcpVerdict:
    """Mid-market consumer brands, creative/marketing leaders, never agencies.

    Level 3 admits a larger-than-band brand only when there is real client
    evidence: "enterprise" widens the size band, it never admits another kind of
    company.
    """
    title = contact.job_title.lower()
    company = lower_join(contact.company_name, contact.company_description)
    if any_in(company, AGENCY_WORDS):
        return IcpVerdict(False, None, "agency, not a brand")
    if contact.company_type != "B2C":
        return IcpVerdict(False, None, f"company type {contact.company_type or 'unknown'}")
    leader = _is_function_leader(title)
    exec_ = bool(any_in(title, EXEC_WORDS))
    if not (leader or exec_):
        return IcpVerdict(False, None, "role is not a creative/marketing decision maker")
    band = _in_band(contact.company_staff_count, profile.staff_min, profile.staff_max)
    if band is False:
        too_big = (profile.staff_max is not None and contact.company_staff_count is not None
                   and contact.company_staff_count >= profile.staff_max)
        if too_big and (contact.has_billing_relationship or contact.project_count):
            return IcpVerdict(True, 3, "larger brand, but a past client")
        return IcpVerdict(False, None, "outside the target size band")
    if leader:
        return IcpVerdict(True, 1, "creative/marketing leader at a consumer brand")
    return IcpVerdict(True, 2, "executive generalist at a consumer brand")


@register_strategy("agency_side")
def agency_side_strategy(contact: Contact, profile: ClientProfile) -> IcpVerdict:
    """Owners and leaders at creative or PR agencies, the buyers for this client."""
    title = contact.job_title.lower()
    company = lower_join(contact.company_name, contact.company_description)
    kind = any_in(company, AGENCY_WORDS)
    if not kind:
        return IcpVerdict(False, None, "not an agency or PR firm")
    if any_in(title, EXEC_WORDS):
        return IcpVerdict(True, 1, f"owner/principal at {_KIND_LABEL[kind]}")
    if any_in(title, LEADER_WORDS):
        return IcpVerdict(True, 2, f"leader at {_KIND_LABEL[kind]}")
    return IcpVerdict(False, None, f"at {_KIND_LABEL[kind]}, but not a decision maker")


@register_strategy("keyword_naive")
def naive_keyword_strategy(contact: Contact, profile: ClientProfile) -> IcpVerdict:
    """The anti-pattern, kept only as a baseline to measure against.

    Any profile word in the title OR the company counts as ICP. A software
    platform "for consumer brands" or a post house "for consumer brands" shares
    the client's vocabulary, so this promotes exactly the wrong side of the deal.
    """
    words = tokens(profile.ideal_company_profile, profile.target_contact_profile)
    hit = words & tokens(contact.job_title, contact.company_name, contact.company_description)
    if hit:
        return IcpVerdict(True, 2, f"keyword match ({sorted(hit)[0]})")
    return IcpVerdict(False, None, "no keyword match")


def generic_strategy(contact: Contact, profile: ClientProfile) -> IcpVerdict:
    """Keyword fallback from the client's own profile prose.

    A company-word match on its own is never enough. A company-only match is how
    a keyword ICP promotes the platforms a client integrates with and the rival
    shops in its own market: they share the client's vocabulary without being
    buyers. So the contact's role must match the target profile as well.
    """
    role_terms = tokens(profile.target_contact_profile)
    company_terms = tokens(profile.ideal_company_profile)
    role_hit = role_terms & tokens(contact.job_title)
    company_hit = company_terms & tokens(contact.company_name, contact.company_description)
    if role_hit and company_hit:
        return IcpVerdict(True, 2, f"role ({sorted(role_hit)[0]}) and company "
                                   f"({sorted(company_hit)[0]}) match the profile")
    if company_hit:
        return IcpVerdict(False, None, "company words match, role does not")
    return IcpVerdict(False, None, "no profile match")
