from __future__ import annotations

from datetime import date

import pytest

from selection_agent.models import ClientProfile, Contact, Position

TODAY = date(2026, 11, 30)


@pytest.fixture
def brand_profile() -> ClientProfile:
    """A client that sells to brands and refuses agencies, in a negated sentence."""
    return ClientProfile(
        client_id="brand-side",
        name="Example brand-side studio",
        strategy="brand_side",
        ideal_company_profile="Mid-market consumer brands with in-house teams, not agencies.",
        target_contact_profile="Creative and marketing leaders.",
        anti_icp="Must be a brand. Not an agency or PR firm. Not software platforms.",
        staff_min=100,
        staff_max=2000,
    )


@pytest.fixture
def agency_profile() -> ClientProfile:
    """A client whose buyers ARE agencies."""
    return ClientProfile(
        client_id="agency-side",
        name="Example agency-side consultancy",
        strategy="agency_side",
        ideal_company_profile="Independent creative agencies and PR firms.",
        target_contact_profile="Agency owners and founders.",
        anti_icp="Not in-house brand teams.",
    )


def make_contact(**overrides) -> Contact:
    """A reachable, ICP-shaped brand-side buyer unless overridden."""
    base = dict(
        id="c1", client_id="brand-side", full_name="Alex Example", email="alex@example.com",
        job_title="VP Marketing", company_name="Fernhill Apparel",
        company_description="Consumer apparel brand", company_type="B2C",
        company_staff_count=400, relationship_type="prospect", reactivation_quality="medium",
        narrative="x" * 250,
        past_positions=[Position("Acme Studio"), Position("Globex Goods")],
    )
    base.update(overrides)
    return Contact(**base)
