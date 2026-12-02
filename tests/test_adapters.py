from __future__ import annotations

import json

import pytest
from conftest import make_contact

from selection_agent.adapters import supabase_store
from selection_agent.adapters.claude_icp import (
    ClaudeHaikuIcpClassifier,
    MockIcpClassifier,
    parse_verdict,
)
from selection_agent.adapters.supabase_store import SupabaseStore


def test_supabase_reads_every_page(monkeypatch):
    monkeypatch.setattr(supabase_store, "PAGE_SIZE", 2)
    calls = []

    def fake_get(url, headers):
        calls.append(headers["Range"])
        return [{"contact_id": f"x{len(calls)}"}] * (2 if len(calls) < 3 else 1)

    store = SupabaseStore("https://db.example.com", "test-key", transport=fake_get)
    rows = store.select_all("outreach_sends", "contact_id", client_id="c")
    assert len(rows) == 5 and calls == ["0-1", "2-3", "4-5"]


def test_supabase_requires_env(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    with pytest.raises(RuntimeError):
        SupabaseStore()


def test_claude_adapter_builds_request_and_parses_reply(brand_profile):
    seen = {}

    def fake_post(url, headers, body):
        seen.update(url=url, body=json.loads(body))
        return {"content": [{"type": "text",
                             "text": '{"icp": true, "level": 1, "reason": "brand leader"}'}]}

    verdict = ClaudeHaikuIcpClassifier("test-key", transport=fake_post)(make_contact(),
                                                                          brand_profile)
    assert verdict.icp and verdict.level == 1
    assert seen["body"]["model"].startswith("claude-haiku")


def test_unreadable_reply_is_not_icp():
    assert not parse_verdict("sorry, no json").icp


def test_mock_classifier_is_rule_based(brand_profile):
    assert MockIcpClassifier()(make_contact(), brand_profile).icp
