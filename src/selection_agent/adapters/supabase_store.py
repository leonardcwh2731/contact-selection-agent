"""SelectionStore backed by Supabase Postgres, through its PostgREST API.

Production keeps contacts, client profiles and history in Supabase Postgres. The
scorer reads plain columns, so this adapter only needs ``select`` with an
equality filter and page-by-page reads (PostgREST caps a response at 1,000 rows
by default, so every read is paginated with the ``Range`` header).

Env: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY. Table names are configurable; the
defaults are generic names for this repo, not the production schema.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Callable, Dict, List, Optional

from ..models import ClientHistory, ClientProfile, Contact, RankedContact

Transport = Callable[[str, Dict[str, str]], List[dict]]
PAGE_SIZE = 1000

DEFAULT_TABLES = {
    "profiles": "client_profiles",
    "contacts": "contacts",
    "suggestions": "suggestion_log",
    "sends": "outreach_sends",
    "bad": "bad_contact_reports",
    "scores": "contact_scores",
}


def _http_get(url: str, headers: Dict[str, str]) -> List[dict]:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - https URL from env
        return json.loads(resp.read().decode())


class SupabaseStore:
    """Read a client's data from Supabase; write scores back with an upsert."""

    def __init__(self, url: Optional[str] = None, key: Optional[str] = None,
                 tables: Optional[Dict[str, str]] = None,
                 transport: Optional[Transport] = None) -> None:
        self.url = (url or os.environ.get("SUPABASE_URL", "")).rstrip("/")
        self.key = key or os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
        if not self.url or not self.key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set")
        self.tables = {**DEFAULT_TABLES, **(tables or {})}
        self._get = transport or _http_get

    def _headers(self, start: int) -> Dict[str, str]:
        return {"apikey": self.key, "Authorization": f"Bearer {self.key}",
                "Range-Unit": "items", "Range": f"{start}-{start + PAGE_SIZE - 1}"}

    def select_all(self, table: str, columns: str, **eq: str) -> List[dict]:
        """Every row matching the equality filters, read page by page."""
        query = {"select": columns, **{k: f"eq.{v}" for k, v in eq.items()}}
        url = f"{self.url}/rest/v1/{table}?{urllib.parse.urlencode(query)}"
        rows: List[dict] = []
        start = 0
        while True:
            page = self._get(url, self._headers(start))
            rows.extend(page)
            if len(page) < PAGE_SIZE:
                return rows
            start += PAGE_SIZE

    def profile(self, client_id: str) -> ClientProfile:
        rows = self.select_all(self.tables["profiles"], "*", client_id=client_id)
        return ClientProfile.from_dict(rows[0])

    def contacts(self, client_id: str) -> List[Contact]:
        return [Contact.from_dict(r)
                for r in self.select_all(self.tables["contacts"], "*", client_id=client_id)]

    def history(self, client_id: str) -> ClientHistory:
        sugg = self.select_all(self.tables["suggestions"], "contact_id,delivered",
                               client_id=client_id)
        sends = self.select_all(self.tables["sends"], "contact_id", client_id=client_id)
        bad = self.select_all(self.tables["bad"], "contact_id", client_id=client_id)
        return ClientHistory(
            delivered_ids=[r["contact_id"] for r in sugg if r.get("delivered")],
            reached_out_ids=sorted({r["contact_id"] for r in sends}),
            bad_contact_ids=sorted({r["contact_id"] for r in bad}),
        )

    def save_scores(self, client_id: str, ranked: List[RankedContact]) -> None:
        body = json.dumps([
            {"client_id": client_id, "contact_id": r.contact.id, "tier": r.tier,
             "rank": r.rank, "score": r.result.score, "summary": r.result.summary}
            for r in ranked
        ]).encode()
        req = urllib.request.Request(
            f"{self.url}/rest/v1/{self.tables['scores']}", data=body, method="POST",
            headers={"apikey": self.key, "Authorization": f"Bearer {self.key}",
                     "Content-Type": "application/json",
                     "Prefer": "resolution=merge-duplicates"})
        with urllib.request.urlopen(req, timeout=30):  # noqa: S310
            pass

    def client_ids(self) -> List[str]:
        return [r["client_id"] for r in self.select_all(self.tables["profiles"], "client_id")]
