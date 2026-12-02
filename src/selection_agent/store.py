"""Storage behind a small interface: in-memory for tests, SQLite for runs.

The agent reads a client's profile, contacts and history, and writes scores.
Nothing else. Swapping in a hosted database means writing one more class with
these five methods.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Protocol

from .models import ClientHistory, ClientProfile, Contact, RankedContact


class SelectionStore(Protocol):
    """What the selection agent needs from storage."""

    def profile(self, client_id: str) -> ClientProfile: ...

    def contacts(self, client_id: str) -> List[Contact]: ...

    def history(self, client_id: str) -> ClientHistory: ...

    def save_scores(self, client_id: str, ranked: List[RankedContact]) -> None: ...

    def client_ids(self) -> List[str]: ...


class InMemoryStore:
    """A dict-backed store, loaded from the JSON fixtures in ``data/sample``."""

    def __init__(self) -> None:
        self._profiles: Dict[str, ClientProfile] = {}
        self._contacts: Dict[str, List[Contact]] = {}
        self._history: Dict[str, ClientHistory] = {}
        self.saved: Dict[str, List[RankedContact]] = {}

    @classmethod
    def from_sample_dir(cls, folder: Path) -> InMemoryStore:
        """Load clients.json, contacts.json and history.json from ``folder``."""
        store = cls()
        for raw in json.loads((folder / "clients.json").read_text()):
            store.add_profile(ClientProfile.from_dict(raw))
        for raw in json.loads((folder / "contacts.json").read_text()):
            store.add_contact(Contact.from_dict(raw))
        for cid, raw in json.loads((folder / "history.json").read_text()).items():
            store._history[cid] = ClientHistory(**raw)
        return store

    def add_profile(self, profile: ClientProfile) -> None:
        """Register a client profile."""
        self._profiles[profile.client_id] = profile

    def add_contact(self, contact: Contact) -> None:
        """Add one contact under its client."""
        self._contacts.setdefault(contact.client_id, []).append(contact)

    def set_history(self, client_id: str, history: ClientHistory) -> None:
        """Replace a client's history."""
        self._history[client_id] = history

    def profile(self, client_id: str) -> ClientProfile:
        return self._profiles[client_id]

    def contacts(self, client_id: str) -> List[Contact]:
        return list(self._contacts.get(client_id, []))

    def history(self, client_id: str) -> ClientHistory:
        return self._history.get(client_id, ClientHistory())

    def save_scores(self, client_id: str, ranked: List[RankedContact]) -> None:
        self.saved[client_id] = ranked

    def client_ids(self) -> List[str]:
        return sorted(self._profiles)


class SQLiteScoreSink:
    """Persist scores to SQLite so a ranking can be explained later from the row."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.conn = sqlite3.connect(path or ":memory:")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS contact_scores ("
            " client_id TEXT, contact_id TEXT, tier TEXT, rank INTEGER,"
            " score INTEGER, breakdown TEXT, PRIMARY KEY (client_id, contact_id))"
        )

    def write(self, client_id: str, ranked: List[RankedContact]) -> int:
        """Upsert one row per contact. Returns the number of rows written."""
        rows = [
            (client_id, r.contact.id, r.tier, r.rank, r.result.score,
             json.dumps({k: asdict(v) for k, v in r.result.dimensions.items()}))
            for r in ranked
        ]
        self.conn.executemany(
            "INSERT OR REPLACE INTO contact_scores VALUES (?, ?, ?, ?, ?, ?)", rows
        )
        self.conn.commit()
        return len(rows)

    def top(self, client_id: str, limit: int = 5) -> List[tuple]:
        """Highest-scoring rows for one client."""
        cur = self.conn.execute(
            "SELECT contact_id, tier, rank, score FROM contact_scores WHERE client_id = ?"
            " ORDER BY score IS NULL, score DESC LIMIT ?",
            (client_id, limit),
        )
        return cur.fetchall()
