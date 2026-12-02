from __future__ import annotations

from datetime import date

from conftest import TODAY, make_contact

from selection_agent.tiering import (
    CLIENT_ACTIVE_DAYS,
    assign_ranks,
    assign_tier,
    client_evidence,
)

RECENT = "2026-10-01"
AGENCY = dict(company_name="Elmstead Creative Agency", company_type="B2B")


def tier(contact, profile):
    return assign_tier(contact, profile, TODAY)[0]


def test_do_not_contact_wins_over_icp_and_evidence(brand_profile):
    c = make_contact(do_not_contact=True, has_billing_relationship=True,
                     last_interaction_date=RECENT)
    assert tier(c, brand_profile) == "E"


def test_unverified_email_is_tier_d(brand_profile):
    assert tier(make_contact(email_status="not_found"), brand_profile) == "D"


def test_do_not_contact_beats_unreachable(brand_profile):
    c = make_contact(do_not_contact=True, email_status="not_found")
    assert tier(c, brand_profile) == "E"


def test_non_icp_is_c_even_with_billing(brand_profile):
    c = make_contact(has_billing_relationship=True, last_interaction_date=RECENT, **AGENCY)
    t, why = assign_tier(c, brand_profile, TODAY)
    assert t == "C" and "not ICP" in why


def test_non_icp_contact_never_lands_in_e(brand_profile):
    # The old "no business opportunity" test is gone: a reachable non-ICP contact is C.
    c = make_contact(relationship_type="connector", reactivation_quality="low",
                     job_title="Office Manager", **AGENCY)
    assert tier(c, brand_profile) == "C"


def test_icp_with_recent_client_evidence_is_a(brand_profile):
    for evidence in (dict(has_billing_relationship=True), dict(revenue_total=5000.0),
                     dict(project_count=1)):
        c = make_contact(last_interaction_date=RECENT, **evidence)
        assert tier(c, brand_profile) == "A", evidence


def test_icp_without_client_evidence_is_b(brand_profile):
    # The relationship label does not decide the tier; evidence does.
    c = make_contact(relationship_type="client", last_interaction_date=RECENT)
    t, why = assign_tier(c, brand_profile, TODAY)
    assert t == "B" and "no client evidence" in why


def test_six_months_of_silence_drops_a_client_to_b(brand_profile):
    edge = TODAY.toordinal() - CLIENT_ACTIVE_DAYS
    on_edge = date.fromordinal(edge).isoformat()
    past = date.fromordinal(edge - 1).isoformat()
    assert tier(make_contact(has_billing_relationship=True, last_interaction_date=on_edge),
                brand_profile) == "A"
    t, why = assign_tier(make_contact(has_billing_relationship=True,
                                      last_interaction_date=past), brand_profile, TODAY)
    assert t == "B" and "past client" in why


def test_unknown_interaction_date_does_not_demote(brand_profile):
    c = make_contact(has_billing_relationship=True, last_interaction_date="")
    assert tier(c, brand_profile) == "A"


def test_evidence_from_a_previous_company_does_not_count(brand_profile):
    moved = make_contact(has_billing_relationship=True, last_interaction_date=RECENT,
                         last_touch_company="Ashgrove Beverage")
    ok, why = client_evidence(moved)
    assert not ok and "Ashgrove Beverage" in why
    assert tier(moved, brand_profile) == "B"
    same = make_contact(has_billing_relationship=True, last_interaction_date=RECENT,
                        last_touch_company="fernhill  APPAREL")
    assert tier(same, brand_profile) == "A"


def test_rank_is_gapless_tier_first_and_skips_d_e():
    tiers = {"a1": "A", "a2": "A", "b1": "B", "c1": "C", "d1": "D", "e1": "E"}
    scores = {"a1": 10.0, "a2": 90.0, "b1": 99.0, "c1": 50.0}
    ranks = assign_ranks(tiers, scores)
    assert ranks == {"a2": 1, "a1": 2, "b1": 3, "c1": 4, "d1": None, "e1": None}


def test_rank_ties_break_on_id_so_it_is_reproducible():
    ranks = assign_ranks({"z": "A", "m": "A"}, {"z": 5.0, "m": 5.0})
    assert ranks == {"m": 1, "z": 2}
