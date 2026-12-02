from __future__ import annotations

from conftest import make_contact

from selection_agent.tiering import assign_ranks, assign_tier, has_business_opportunity


def test_do_not_contact_wins_over_icp(brand_profile):
    tier, _ = assign_tier(make_contact(do_not_contact=True, relationship_type="client"),
                          brand_profile)
    assert tier == "E"


def test_unverified_email_is_tier_d(brand_profile):
    assert assign_tier(make_contact(email_status="not_found"), brand_profile)[0] == "D"


def test_do_not_contact_beats_unreachable(brand_profile):
    c = make_contact(do_not_contact=True, email_status="not_found")
    assert assign_tier(c, brand_profile)[0] == "E"


def test_icp_client_and_prospect_are_tier_a(brand_profile):
    assert assign_tier(make_contact(relationship_type="client"), brand_profile)[0] == "A"
    assert assign_tier(make_contact(relationship_type="prospect"), brand_profile)[0] == "A"


def test_non_icp_client_is_b_and_non_icp_prospect_is_c(brand_profile):
    agency = dict(company_name="Elmstead Creative Agency", company_type="B2B")
    assert assign_tier(make_contact(relationship_type="client", **agency), brand_profile)[0] == "B"
    assert assign_tier(make_contact(relationship_type="prospect", **agency),
                       brand_profile)[0] == "C"


def test_connector_splits_c_or_e_on_business_opportunity(brand_profile):
    base = dict(relationship_type="connector", job_title="Office Manager", company_type="B2B")
    with_opp = make_contact(favors_and_referrals="Introduced two clients",
                            reactivation_quality="low", **base)
    without = make_contact(reactivation_quality="low", **base)
    assert assign_tier(with_opp, brand_profile)[0] == "C"
    assert assign_tier(without, brand_profile)[0] == "E"


def test_icp_connector_never_lands_in_e(brand_profile):
    c = make_contact(relationship_type="connector", reactivation_quality="low")
    assert assign_tier(c, brand_profile)[0] == "C"


def test_business_opportunity_reads_strategic_value():
    ok, why = has_business_opportunity(make_contact(reactivation_quality="low",
                                                    strategic_value_type="Referral source"))
    assert ok and "referral" in why


def test_rank_is_gapless_tier_first_and_skips_d_e():
    tiers = {"a1": "A", "a2": "A", "b1": "B", "c1": "C", "d1": "D", "e1": "E"}
    scores = {"a1": 10.0, "a2": 90.0, "b1": 99.0, "c1": 50.0}
    ranks = assign_ranks(tiers, scores)
    assert ranks == {"a2": 1, "a1": 2, "b1": 3, "c1": 4, "d1": None, "e1": None}


def test_rank_ties_break_on_id_so_it_is_reproducible():
    ranks = assign_ranks({"z": "A", "m": "A"}, {"z": 5.0, "m": 5.0})
    assert ranks == {"m": 1, "z": 2}
