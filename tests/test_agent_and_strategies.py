from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from conftest import TODAY, make_contact

from selection_agent.agent import rank_pool
from selection_agent.models import ClientHistory, ClientProfile, ScoreResult
from selection_agent.store import InMemoryStore, SQLiteScoreSink
from selection_agent.strategies import (
    IcpVerdict,
    generic_strategy,
    icp_verdict,
    register_strategy,
)

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"


def test_scored_contacts_sit_above_unscored(brand_profile):
    contacts = [make_contact(id=i) for i in ("a", "b", "c")]
    pre = {"a": ScoreResult("a", None, error="not scored yet"), "b": ScoreResult("b", 5),
           "c": ScoreResult("c", 60)}
    ranking = rank_pool(contacts, brand_profile, ClientHistory(), TODAY, precomputed=pre)
    assert [r.contact.id for r in ranking.scan_list] == ["c", "b", "a"]


def test_delivered_contacts_are_in_cooldown_not_in_scan_list(brand_profile):
    contacts = [make_contact(id="a"), make_contact(id="b")]
    ranking = rank_pool(contacts, brand_profile, ClientHistory(delivered_ids=["a"]), TODAY)
    assert [r.contact.id for r in ranking.scan_list] == ["b"]
    assert {r.contact.id for r in ranking.all_contacts} == {"a", "b"}


def test_unknown_strategy_falls_back_to_generic():
    profile = ClientProfile("x", "X", strategy="does-not-exist",
                            ideal_company_profile="skincare brands",
                            target_contact_profile="marketing leaders")
    buyer = make_contact(company_name="Rosebay Skincare", job_title="Head of Marketing")
    assert icp_verdict(buyer, profile).icp


def test_generic_needs_role_and_company_not_company_alone():
    profile = ClientProfile("x", "X", ideal_company_profile="consumer skincare brands",
                            target_contact_profile="marketing leaders")
    platform = make_contact(company_name="Tidewater Commerce Cloud",
                            company_description="Software platform for consumer skincare brands",
                            job_title="Partner Manager")
    verdict = generic_strategy(platform, profile)
    assert not verdict.icp and "role does not" in verdict.reason


def test_registered_strategy_is_used_and_errors_are_contained():
    @register_strategy("test_only_boom")
    def boom(contact, profile):  # noqa: ARG001
        raise RuntimeError("bad plug-in")

    @register_strategy("test_only_yes")
    def yes(contact, profile):  # noqa: ARG001
        return IcpVerdict(True, 1, "always")

    c = make_contact()
    assert icp_verdict(c, ClientProfile("x", "X", strategy="test_only_yes")).icp
    verdict = icp_verdict(c, ClientProfile("x", "X", strategy="test_only_boom"))
    assert not verdict.icp and "strategy error" in verdict.reason


def test_brand_side_outlier_needs_client_evidence(brand_profile):
    big = dict(company_staff_count=20000)
    assert not icp_verdict(make_contact(**big), brand_profile).icp
    assert icp_verdict(make_contact(has_billing_relationship=True, **big), brand_profile).level == 3


def test_sqlite_sink_round_trip(brand_profile):
    ranking = rank_pool([make_contact(id="a"), make_contact(id="b", do_not_contact=True)],
                        brand_profile, ClientHistory(), TODAY)
    sink = SQLiteScoreSink()
    assert sink.write("brand-side", ranking.all_contacts) == 2
    top = sink.top("brand-side")
    assert top[0][0] == "a" and top[-1][3] is None


def test_sample_data_full_agent_keeps_not_buyers_out_of_top_15():
    store = InMemoryStore.from_sample_dir(SAMPLE)
    labels = {c["id"]: c["archetype"]
              for c in json.loads((SAMPLE / "contacts.json").read_text())}
    today = date.fromisoformat(json.loads((SAMPLE / "meta.json").read_text())["as_of"])
    not_buyers = {"vendor", "crew", "platform", "rival", "newsletter", "marketplace",
                  "inhouse", "freelancer"}
    for client_id in store.client_ids():
        ranking = rank_pool(store.contacts(client_id), store.profile(client_id),
                            store.history(client_id), today)
        top = [labels[r.contact.id] for r in ranking.scan_list[:15]]
        assert not set(top) & not_buyers, (client_id, top)
