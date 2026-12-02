"""End-to-end demo on the synthetic fixtures. No keys, no network.

For each fictional client it:
1. tiers every contact A-E and builds the gapless A -> B -> C rank,
2. learns from the client's own history (or stays silent if it is too thin),
3. scores the eligible pool and prints the top of the scan list with reasons,
4. compares the top 15 against a naive keyword-ICP baseline with no buyer gate.

Run:  python examples/run_demo.py
"""
from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path

from selection_agent.agent import PoolRanking, rank_pool
from selection_agent.buyer_fit import VENDOR_PENALTY
from selection_agent.models import ClientProfile, RankedContact
from selection_agent.store import InMemoryStore, SQLiteScoreSink
from selection_agent.tiering import tier_counts

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample"
TOP_N = 15

# Fixture labels for contacts who are not buyers for that client. Used only to
# measure the demo; the agent never reads them.
NOT_BUYERS = {
    "brand-side": {"vendor", "crew", "platform", "rival", "newsletter", "marketplace"},
    "agency-side": {"vendor", "platform", "inhouse", "freelancer", "newsletter"},
}


def not_buyers_in_top(ranking: PoolRanking, labels: dict, client_id: str) -> int:
    top = ranking.scan_list[:TOP_N]
    return sum(1 for r in top if labels[r.contact.id] in NOT_BUYERS[client_id])


def card(pos: int, r: RankedContact) -> str:
    c = r.contact
    lines = [f"  {pos:>2}. {r.result.score:>3}  Tier {r.tier} · rank {r.rank:<4}"
             f"{c.full_name} — {c.job_title}, {c.company_name}"]
    for key, dim in r.result.dimensions.items():
        pts = f"{dim.points:g}/{dim.max_points:g}" if dim.max_points else f"{dim.points:+g}"
        lines.append(f"        {key:<10}{pts:>7}  {dim.reason}")
    return "\n".join(lines)


def show_client(store: InMemoryStore, client_id: str, today: date, labels: dict,
                sink: SQLiteScoreSink) -> None:
    profile: ClientProfile = store.profile(client_id)
    contacts, history = store.contacts(client_id), store.history(client_id)
    full = rank_pool(contacts, profile, history, today)
    naive_profile = dataclasses.replace(profile, strategy="keyword_naive")
    naive = rank_pool(contacts, naive_profile, history, today,
                      apply_buyer_fit=False, use_evidence=False)
    gated = rank_pool(contacts, naive_profile, history, today, use_evidence=False)

    print("=" * 78)
    print(f"{profile.name}  ·  strategy '{profile.strategy}'")
    print(f"  ICP: {profile.ideal_company_profile}")
    print(f"  Anti-ICP: {profile.anti_icp}")
    counts = tier_counts(r.tier for r in full.all_contacts)
    print("  Tiers: " + "  ".join(f"{t}={n}" for t, n in counts.items())
          + f"   (eligible pool after cooldown: {len(full.scan_list)})")

    ev = full.evidence.stats()
    if ev["trusted"]:
        print(f"  Learning: {ev['reached_out']} reach-outs of {ev['delivered']} delivered "
              f"(rate {ev['reach_rate']}), {ev['positive_tokens']} positive and "
              f"{ev['negative_tokens']} negative pattern words: "
              f"{', '.join(sorted(full.evidence.negative_tokens)) or 'none'}")
    else:
        print(f"  Learning: silent. Only {ev['reached_out']} reach-outs of "
              f"{ev['delivered']} delivered (rate {ev['reach_rate']}), too thin to learn from.")

    print(f"\n  Not-a-buyer contacts in the top {TOP_N}:")
    print(f"    keyword ICP, no buyer gate   {not_buyers_in_top(naive, labels, client_id):>2}")
    print(f"    keyword ICP + buyer gate     {not_buyers_in_top(gated, labels, client_id):>2}")
    print(f"    client strategy + gate + learning  "
          f"{not_buyers_in_top(full, labels, client_id):>2}")

    print("\n  Top 5 of the scan list (score orders the list; rank is the tier-first A-B-C order,")
    print("  which also counts contacts in suggestion cooldown):")
    for pos, r in enumerate(full.scan_list[:5], start=1):
        print(card(pos, r))

    demoted = [r for r in full.scan_list if "buyer_fit" in r.result.dimensions]
    vendors = [r for r in demoted if r.result.dimensions["buyer_fit"].points <= -VENDOR_PENALTY]
    demoted = vendors or demoted
    if demoted:
        worst = max(demoted, key=lambda r: (r.result.score or 0)
                    - r.result.dimensions["buyer_fit"].points)
        pos = full.scan_list.index(worst) + 1
        print(f"\n  Strongest contact before the buyer gate (now #{pos} of "
              f"{len(full.scan_list)}, still in the pool):")
        print(card(pos, worst))

    written = sink.write(client_id, full.all_contacts)
    print(f"\n  Saved {written} scored rows to SQLite.\n")


def main() -> None:
    meta = json.loads((SAMPLE / "meta.json").read_text())
    today = date.fromisoformat(meta["as_of"])
    labels = {c["id"]: c["archetype"] for c in json.loads((SAMPLE / "contacts.json").read_text())}
    store = InMemoryStore.from_sample_dir(SAMPLE)
    sink = SQLiteScoreSink()
    print(f"Contact selection agent demo · as of {today} · synthetic data, two fictional clients\n")
    for client_id in store.client_ids():
        show_client(store, client_id, today, labels, sink)


if __name__ == "__main__":
    main()
