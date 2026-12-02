"""Is this contact a buyer, or someone the client buys from?

A vendor can look like a great contact on paper: real billing, a long thread,
a senior title. But the money moved the other way. This gate demotes vendors,
broadcast-only senders and one-sided cold threads so they sink below real
buyers. It never removes anyone: the pool is the operator's to scan, and a
removal would hide a misclassification instead of showing it.

Three sources, most authoritative first:

1. The relationship evidence extraction already wrote (who invoiced whom).
2. A narrow supplier-craft lexicon that is a vendor role for every client.
3. The client's own anti-ICP prose, read with a negation-aware test.
"""
from __future__ import annotations

from typing import Tuple

from .models import SHAPE_COLD, SHAPE_NEWSLETTER, SHAPE_VENDOR, ClientProfile, Contact
from .text import any_in, lower_join, mentioned_positively

# Penalties (production values). The vendor penalty must exceed the network and
# signal weights together, or a fresh hook could lift a vendor back to the top.
VENDOR_PENALTY = 34.0
NEWSLETTER_PENALTY = 24.0
COLD_PENALTY = 20.0  # below vendor: a thin history is recoverable, the wrong side is not

# Supplier crafts that are vendors to any creative-services client (shortened from
# the production list).
SUPPLIER_COMPANY_TERMS = (
    "post production", "post-production", "visual effects", "color grading",
    "sound design", "equipment rental", "camera rental", "print shop",
    "staffing agency", "recruiting agency", "payroll", "bookkeeping",
)
SUPPLIER_ROLE_TERMS = (
    "freelance", "contractor", "post producer", "line producer", "colorist",
    "camera operator", "sound engineer", "retoucher", "sales representative",
)

# Company kinds a client's anti-ICP prose may refuse.
ANTI_ICP_TERMS = ("agency", "pr firm", "public relations", "production studio",
                  "marketplace", "platform")
# Words that, used positively in the ideal-company prose, mean the client sells to them.
BUYER_KIND_TERMS = ("agency", "agencies", "pr firm", "public relations", "studio")


def client_sells_to(profile: ClientProfile, term: str) -> bool:
    """True when the client's ideal profile names ``term`` as a buyer (not negated)."""
    ideal = lower_join(profile.ideal_company_profile, profile.target_contact_profile)
    return bool(ideal) and mentioned_positively(ideal, term)


def refused_kinds(profile: ClientProfile) -> Tuple[str, ...]:
    """Company kinds the client's anti-ICP prose names, minus any they sell to.

    "Must be a brand, NOT an agency" refuses agencies. A client whose ideal
    profile says "independent agencies" keeps them, because for that client an
    agency is the buyer.
    """
    anti = lower_join(profile.anti_icp, profile.industry_context)
    if not anti:
        return ()
    sells_to_agencies = any(client_sells_to(profile, t) for t in BUYER_KIND_TERMS)
    out = []
    for term in ANTI_ICP_TERMS:
        if term not in anti:
            continue
        if term in ("agency", "pr firm", "public relations") and sells_to_agencies:
            continue
        out.append(term)
    return tuple(out)


def buyer_fit(contact: Contact, profile: ClientProfile) -> Tuple[float, str]:
    """Return (penalty_points, reason). (0.0, "") means a normal buyer."""
    try:
        if contact.engagement_shape == SHAPE_VENDOR:
            return VENDOR_PENALTY, "vendor: they serve this client (billing/delivery evidence)"
        if contact.engagement_shape == SHAPE_NEWSLETTER:
            return NEWSLETTER_PENALTY, "newsletter only, no two-way relationship"

        title = contact.job_title.lower()
        company = lower_join(contact.company_name, contact.company_description)
        craft = any_in(company, SUPPLIER_COMPANY_TERMS) or any_in(title, SUPPLIER_COMPANY_TERMS)
        if craft:
            return VENDOR_PENALTY, f"supplier craft ({craft}): a service this client buys"
        role = any_in(title, SUPPLIER_ROLE_TERMS)
        if role:
            return VENDOR_PENALTY, f"crew/supplier role ({role}): not a buyer"

        kind = any_in(company, refused_kinds(profile))
        if kind:
            return VENDOR_PENALTY, f"the client's anti-ICP refuses this kind of company ({kind})"

        if contact.engagement_shape == SHAPE_COLD:
            return COLD_PENALTY, "one-sided history, no real two-way relationship yet"
        return 0.0, ""
    except Exception:  # noqa: BLE001 - the gate must never break a score
        return 0.0, ""
