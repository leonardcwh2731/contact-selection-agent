from __future__ import annotations

from conftest import make_contact

from selection_agent import evidence as ev_mod
from selection_agent.evidence import build_evidence, evidence_adjustment
from selection_agent.models import ClientHistory


def _roster(n_reached: int, title: str = "VP Marketing", company: str = "Fernhill Skincare"):
    return {f"r{i}": make_contact(id=f"r{i}", job_title=title, company_name=company)
            for i in range(n_reached)}


def test_thin_history_stays_silent():
    roster = _roster(ev_mod.MIN_POSITIVE_CONTACTS - 1)
    hist = ClientHistory(delivered_ids=list(roster), reached_out_ids=list(roster))
    ev = build_evidence("x", hist, roster)
    assert not ev.trusted and ev.positive_tokens == {}
    assert evidence_adjustment(make_contact(company_name="Fernhill Skincare"), ev) == (0.0, "")


def test_enough_reach_outs_boost_lookalikes():
    roster = _roster(10)
    hist = ClientHistory(delivered_ids=list(roster), reached_out_ids=list(roster))
    ev = build_evidence("x", hist, roster)
    delta, why = evidence_adjustment(make_contact(id="new", company_name="Moonridge Skincare"), ev)
    assert delta > 0 and "skincare" in why


def test_unreached_penalty_only_when_reach_rate_is_high():
    roster = _roster(10)
    roster["s1"] = make_contact(id="s1", job_title="Analyst", company_name="Thistle Labs")
    delivered = list(roster)
    high = build_evidence("x", ClientHistory(delivered, list(_roster(10))), roster)
    assert high.penalise_unreached
    assert evidence_adjustment(roster["s1"], high)[0] == -ev_mod.UNREACHED_PENALTY

    many = {f"d{i}": make_contact(id=f"d{i}") for i in range(60)}
    many.update(roster)
    low = build_evidence("x", ClientHistory(list(many), list(_roster(10))), many)
    assert low.trusted and not low.penalise_unreached
    assert evidence_adjustment(roster["s1"], low)[0] == 0.0


def test_generic_role_words_never_become_negative_patterns():
    bad = {f"b{i}": make_contact(id=f"b{i}", job_title="Senior Manager",
                                 company_name="Quillfeather Marketplace") for i in range(5)}
    ev = build_evidence("x", ClientHistory(bad_contact_ids=list(bad)), bad)
    assert "manager" not in ev.negative_tokens and "senior" not in ev.negative_tokens
    assert "marketplace" in ev.negative_tokens


def test_word_with_positive_support_is_not_a_bad_pattern():
    good = _roster(10, company="Larkspur Skincare")
    bad = {f"b{i}": make_contact(id=f"b{i}", job_title="Buyer",
                                 company_name="Larkspur Skincare") for i in range(4)}
    roster = {**good, **bad}
    hist = ClientHistory(list(good), list(good), list(bad))
    ev = build_evidence("x", hist, roster)
    assert "skincare" in ev.positive_tokens and "skincare" not in ev.negative_tokens


def test_single_occurrence_is_never_a_rule():
    bad = {"b0": make_contact(id="b0", company_name="Sagebrush Wholesale")}
    ev = build_evidence("x", ClientHistory(bad_contact_ids=["b0"]), bad)
    assert ev.negative_tokens == {}
