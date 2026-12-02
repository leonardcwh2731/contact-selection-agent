from __future__ import annotations

from conftest import TODAY, make_contact

from selection_agent import scoring
from selection_agent.agent import rank_pool
from selection_agent.buyer_fit import VENDOR_PENALTY, buyer_fit, refused_kinds
from selection_agent.models import ClientHistory
from selection_agent.text import mentioned_positively


def test_relationship_evidence_marks_a_vendor(brand_profile):
    pen, why = buyer_fit(make_contact(engagement_shape="vendor_serves_client"), brand_profile)
    assert pen == VENDOR_PENALTY and "vendor" in why


def test_supplier_lexicon_catches_crew_roles(brand_profile):
    pen, why = buyer_fit(make_contact(job_title="Senior Colorist"), brand_profile)
    assert pen == VENDOR_PENALTY and "colorist" in why


def test_vendor_penalty_exceeds_network_plus_signals():
    assert VENDOR_PENALTY > scoring.W_NETWORK + scoring.W_SIGNALS


def test_negated_agency_in_ideal_profile_does_not_disable_the_refusal(brand_profile):
    # The production lesson: "not agencies" contains the word "agency".
    assert "agenc" in brand_profile.ideal_company_profile.lower()
    assert "agency" in refused_kinds(brand_profile)
    pen, _ = buyer_fit(make_contact(company_name="Elmstead Creative Agency"), brand_profile)
    assert pen == VENDOR_PENALTY


def test_client_that_sells_to_agencies_is_not_penalised_for_them(agency_profile):
    c = make_contact(client_id="agency-side", company_name="Elmstead Creative Agency",
                     job_title="Founder")
    assert buyer_fit(c, agency_profile) == (0.0, "")


def test_mentioned_positively_handles_negation_and_clauses():
    assert not mentioned_positively("Must be a brand, not an agency.", "agency")
    assert mentioned_positively("We avoid big holding groups. Agencies are our buyers.", "agenc")
    assert mentioned_positively("Not freelancers; independent agencies only.", "agenc")
    assert not mentioned_positively("Brands only, never agencies or PR firms.", "pr firm")


def test_demotion_never_deletes(brand_profile):
    vendor = make_contact(id="v1", relationship_type="client",
                          engagement_shape="vendor_serves_client")
    buyer = make_contact(id="b1")
    ranking = rank_pool([vendor, buyer], brand_profile, ClientHistory(), TODAY)
    ids = [r.contact.id for r in ranking.scan_list]
    assert ids == ["b1", "v1"]
