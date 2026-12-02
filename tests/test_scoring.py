from __future__ import annotations

from conftest import TODAY, make_contact

from selection_agent import scoring
from selection_agent.models import Position, Signal
from selection_agent.scoring import (
    distinct_past_companies,
    score_contact,
    score_network,
    score_relationship,
    score_signals,
)


def test_weights_sum_to_100():
    total = scoring.W_ICP + scoring.W_RELATIONSHIP + scoring.W_NETWORK + scoring.W_SIGNALS
    assert total == 100


def test_network_counts_distinct_companies_not_promotions():
    c = make_contact(past_positions=[Position("Acme Studio", "Manager"),
                                     Position("acme studio", "Director"),
                                     Position("Acme Studio ", "VP")])
    assert distinct_past_companies(c) == 1
    assert score_network(c)[0] == 5


def test_cc_only_contact_loses_relationship_points():
    rich = dict(reactivation_quality="high", narrative="x" * 700)
    normal, _ = score_relationship(make_contact(**rich))
    cc, why = score_relationship(make_contact(sub_relationship_type="cc-only", **rich))
    assert cc == normal - scoring.CC_ONLY_PENALTY
    assert "cc-only" in why


def test_relationship_is_capped():
    c = make_contact(has_billing_relationship=True, reactivation_quality="high",
                     narrative="x" * 900, unfinished_threads="y", favors_and_referrals="z")
    assert score_relationship(c)[0] == scoring.W_RELATIONSHIP


def test_stale_and_off_function_signals_score_zero():
    stale = Signal("company_news", "2025-01-01")
    off_function = Signal("linkedin_post", "2026-11-20", functions=["finance"])
    pts, _ = score_signals(make_contact(signals=[stale, off_function]), TODAY)
    assert pts == 0


def test_recent_move_gets_full_signal_points():
    pts, why = score_signals(make_contact(signals=[Signal("job_change", "2026-11-01")]), TODAY)
    assert pts == scoring.W_SIGNALS and "job_change" in why


def test_score_is_clamped_at_zero(brand_profile):
    c = make_contact(company_type="B2B", engagement_shape="vendor_serves_client",
                     reactivation_quality="low", narrative="", past_positions=[])
    assert score_contact(c, brand_profile, TODAY).score == 0


def test_bad_row_returns_unscored_instead_of_raising(brand_profile):
    c = make_contact()
    c.past_positions = None  # corrupt row
    result = score_contact(c, brand_profile, TODAY)
    assert result.score is None and result.error


def test_every_dimension_carries_a_reason(brand_profile):
    result = score_contact(make_contact(), brand_profile, TODAY)
    assert all(d.reason for d in result.dimensions.values())
