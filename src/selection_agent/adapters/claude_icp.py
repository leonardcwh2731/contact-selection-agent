"""ICP classification with Claude Haiku, plus a mock.

In production the selection score itself is deterministic Python. The language
work happens upstream: Claude Haiku classifies ICP fit and extracts the
relationship shape, and those labels are stored as columns the scorer reads.
This adapter shows that upstream step as an ICP strategy.

The mock is the default. ``ClaudeHaikuIcpClassifier`` calls the Anthropic
Messages API with ANTHROPIC_API_KEY from the environment.
"""
from __future__ import annotations

import json
import os
import urllib.request
from typing import Callable, Dict, Optional

from ..models import ClientProfile, Contact
from ..strategies import IcpVerdict, agency_side_strategy, brand_side_strategy, generic_strategy

MODEL = "claude-haiku-4-5-20251001"
API_URL = "https://api.anthropic.com/v1/messages"

# example prompt, simplified
PROMPT = (
    "You judge whether a contact fits a B2B agency's ideal client profile.\n"
    "Ideal company: {ideal}\nIdeal contact: {target}\nNever a fit: {anti}\n\n"
    "Contact: {title} at {company} ({description}).\n"
    'Reply with JSON only: {{"icp": true|false, "level": 1|2|3|null, "reason": "<10 words"}}'
)

Transport = Callable[[str, Dict[str, str], bytes], dict]


def _http_post(url: str, headers: Dict[str, str], body: bytes) -> dict:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed https URL
        return json.loads(resp.read().decode())


def build_prompt(contact: Contact, profile: ClientProfile) -> str:
    """Fill the example prompt for one contact."""
    return PROMPT.format(ideal=profile.ideal_company_profile,
                         target=profile.target_contact_profile, anti=profile.anti_icp,
                         title=contact.job_title, company=contact.company_name,
                         description=contact.company_description)


def parse_verdict(text: str) -> IcpVerdict:
    """Read the model's JSON reply. Anything unreadable is a non-ICP verdict."""
    try:
        start, end = text.index("{"), text.rindex("}") + 1
        data = json.loads(text[start:end])
        return IcpVerdict(bool(data.get("icp")), data.get("level"), str(data.get("reason", "")))
    except (ValueError, TypeError):
        return IcpVerdict(False, None, "unreadable model reply")


class MockIcpClassifier:
    """Default: answers with the rule-based strategy the profile names."""

    def __call__(self, contact: Contact, profile: ClientProfile) -> IcpVerdict:
        rules = {"brand_side": brand_side_strategy, "agency_side": agency_side_strategy}
        return rules.get(profile.strategy, generic_strategy)(contact, profile)


class ClaudeHaikuIcpClassifier:
    """Calls Claude Haiku once per contact. Use it as a registered ICP strategy."""

    def __init__(self, api_key: Optional[str] = None,
                 transport: Optional[Transport] = None) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY must be set")
        self._post = transport or _http_post

    def __call__(self, contact: Contact, profile: ClientProfile) -> IcpVerdict:
        body = json.dumps({
            "model": MODEL, "max_tokens": 100,
            "messages": [{"role": "user", "content": build_prompt(contact, profile)}],
        }).encode()
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        reply = self._post(API_URL, headers, body)
        text = "".join(b.get("text", "") for b in reply.get("content", []))
        return parse_verdict(text)
