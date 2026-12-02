"""Generate synthetic fixtures for two fictional clients into data/sample/.

Everything here is fake: Faker names with a fixed seed, @example.com emails and
invented company names. The mix of contact archetypes mirrors the shapes that
make selection hard: real buyers, vendors with rich billing histories, software
platforms the client integrates with, rival agencies, newsletters, one-sided
cold threads, cc-only contacts, do-not-contact flags, unverified emails, long
silences and people who have moved company since the last conversation.

Run:  python scripts/make_sample_data.py
"""
from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

SEED = 20261130
AS_OF = date(2026, 11, 30)
OUT = Path(__file__).resolve().parent.parent / "data" / "sample"

fake = Faker("en_US")
Faker.seed(SEED)
rng = random.Random(SEED)

PREFIXES = ["Alderbrook", "Ashgrove", "Bramblewood", "Cedarvale", "Driftwood", "Elmstead",
            "Fernhill", "Glenhaven", "Hollowpine", "Larkspur", "Meadowlark", "Pinecrest",
            "Quillfeather", "Rosebay", "Sagebrush", "Tidewater", "Umberlight", "Vinegrove",
            "Juniper", "Copperleaf", "Maplewood", "Harborline", "Summitview", "Brightfield",
            "Kestrel", "Saltmarsh", "Lanternfly", "Bluewater", "Northgate", "Redcedar",
            "Silverpine", "Wildrose", "Stonebridge", "Clearbrook", "Goldcrest", "Ironwood",
            "Moonridge", "Oakhollow", "Riverbend", "Sunfield", "Thistle", "Willowmere"]

CLIENTS = [
    {
        "client_id": "brand-side",
        "name": "Lumenframe Studio (fictional)",
        "strategy": "brand_side",
        "ideal_company_profile": (
            "Mid-market consumer brands with in-house marketing teams, not agencies. "
            "Apparel, beverage, skincare and outdoor goods."
        ),
        "target_contact_profile": "Creative, marketing, brand and content leaders.",
        "anti_icp": (
            "Must be a brand. Not an agency, PR firm or production studio. "
            "Not the software platforms we integrate with."
        ),
        "industry_context": "Our vendors are post-production houses, colorists and rental shops.",
        "staff_min": 100,
        "staff_max": 2000,
    },
    {
        "client_id": "agency-side",
        "name": "Copperline Advisory (fictional)",
        "strategy": "agency_side",
        "ideal_company_profile": "Independent creative agencies and PR firms with 10-200 staff.",
        "target_contact_profile": "Agency owners, founders and managing directors.",
        "anti_icp": "Not in-house brand teams. Not freelancers. Not software platforms.",
        "industry_context": "",
        "staff_min": 10,
        "staff_max": 200,
    },
]


def company(kind: str) -> tuple:
    """(name, description, company_type, staff) for a company archetype."""
    p = rng.choice(PREFIXES)
    if kind == "brand":
        cat = rng.choice(["Apparel", "Beverage", "Skincare", "Outdoor Goods", "Home Goods"])
        return f"{p} {cat}", f"Consumer {cat.lower()} brand sold online and in stores", "B2C", \
            rng.randint(120, 1800)
    if kind == "enterprise":
        cat = rng.choice(["Beverage", "Apparel"])
        return f"{p} {cat} Group", f"Global consumer {cat.lower()} company", "B2C", \
            rng.randint(6000, 40000)
    if kind == "smallbrand":
        return f"{p} Goods", "Small consumer goods brand", "B2C", rng.randint(5, 60)
    if kind == "platform":
        desc = "E-commerce software platform for consumer brands and marketing teams"
        return f"{p} Commerce Cloud", desc, "B2B", rng.randint(300, 3000)
    if kind == "agency":
        cat = rng.choice(["Creative Agency", "PR Firm", "Brand Agency"])
        desc = "Independent creative agency for consumer brands" if "Creative" in cat else (
            "Public relations and communications firm" if "PR" in cat else "Brand agency")
        return f"{p} {cat}", desc, "B2B", rng.randint(12, 180)
    if kind == "post":
        return f"{p} Post", "Post-production and color grading house for consumer brands", \
            "B2B", rng.randint(5, 40)
    if kind == "marketplace":
        return f"{p} Marketplace", "Wholesale marketplace connecting retailers", "B2B", \
            rng.randint(50, 900)
    if kind == "media":
        return f"{p} Weekly", "Industry newsletter and media company", "B2B", rng.randint(5, 50)
    return f"{p} Holdings", "Diversified holding company", "B2B", rng.randint(50, 500)


LEADER_TITLES = ["VP Marketing", "Head of Brand", "Creative Director", "Director of Content",
                 "Chief Marketing Officer", "Director of Brand Marketing", "Head of Social"]
EXEC_TITLES = ["CEO", "Founder", "President", "Co-Founder"]
AGENCY_LEADER_TITLES = ["Managing Director", "Founder", "Executive Creative Director",
                        "Head of Strategy", "Owner"]


def narrative(level: str) -> str:
    base = ("Worked together on seasonal campaign videos; regular calls about briefs, "
            "budgets and timelines; warm two-way exchange over several projects. ")
    if level == "rich":
        return base * 4
    if level == "some":
        return base * 2
    if level == "thin":
        return "Brief exchange about a possible project."
    return ""


def positions(n: int) -> list:
    out = []
    year = 2024
    for _ in range(n):
        name, _, _, _ = company(rng.choice(["brand", "agency", "platform", "other"]))
        out.append({"company": name, "title": rng.choice(LEADER_TITLES + AGENCY_LEADER_TITLES),
                    "start_year": year - 3, "end_year": year})
        year -= 3
    return out


def signals(fresh: bool, functions: list) -> list:
    if not fresh and rng.random() < 0.6:
        return []
    out = []
    kind = rng.choice(["job_change", "promotion", "linkedin_post", "company_news", "hiring"])
    age = rng.randint(3, 60) if fresh else rng.randint(120, 400)
    out.append({"type": kind, "detected_at": (AS_OF - timedelta(days=age)).isoformat(),
                "summary": f"Synthetic {kind.replace('_', ' ')} signal",
                "functions": functions if kind in ("linkedin_post", "hiring") else []})
    return out


def make_contact(cid: str, client_id: str, archetype: str, used_emails: set) -> dict:
    first, last = fake.first_name(), fake.last_name()
    email = f"{first}.{last}".lower()
    while email in used_emails:
        email += str(rng.randint(1, 9))
    used_emails.add(email)
    c = {"id": cid, "client_id": client_id, "full_name": f"{first} {last}",
         "email": f"{email}@example.com", "email_status": "verified",
         "connection_count": rng.choice([150, 320, 640, 900])}
    kind = {"buyer": "brand", "exec": "brand", "enterprise": "enterprise", "smallbrand":
            "smallbrand", "platform": "platform", "rival": "agency", "vendor": "post",
            "crew": "post", "marketplace": "marketplace", "newsletter": "media",
            "cold": "brand", "connector": "other", "deadend": "other", "agencybuyer": "agency",
            "inhouse": "brand", "freelancer": "other"}[archetype]
    name, desc, ctype, staff = company(kind)
    c.update(company_name=name, company_description=desc, company_type=ctype,
             company_staff_count=staff)
    rich = rng.choices(["rich", "some", "thin"], weights=[2, 4, 4])[0]
    rq = rng.choices(["high", "medium", "low"], weights=[2, 4, 4])[0]
    rel = rng.choice(["client", "prospect"])
    fresh = rng.random() < 0.5

    if archetype in ("buyer", "inhouse"):
        c.update(job_title=rng.choice(LEADER_TITLES), relationship_type=rel,
                 reactivation_quality=rq, narrative=narrative(rich),
                 has_billing_relationship=rel == "client" and rng.random() < 0.6,
                 project_count=rng.randint(0, 3) if rel == "client" else 0)
    elif archetype == "exec":
        c.update(job_title=rng.choice(EXEC_TITLES), relationship_type=rel,
                 reactivation_quality=rq, narrative=narrative(rich))
    elif archetype == "enterprise":
        c.update(job_title=rng.choice(LEADER_TITLES), relationship_type="client",
                 has_billing_relationship=True, revenue_total=float(rng.randint(8, 60) * 1000),
                 reactivation_quality="medium", narrative=narrative("some"))
    elif archetype == "smallbrand":
        c.update(job_title=rng.choice(EXEC_TITLES), relationship_type="prospect",
                 reactivation_quality=rq, narrative=narrative("thin"))
    elif archetype == "platform":
        c.update(job_title=rng.choice(["Partner Manager", "Head of Partnerships",
                                       "Director of Agency Partnerships"]),
                 relationship_type="prospect", reactivation_quality="high",
                 narrative=narrative("rich"), unfinished_threads="Integration pilot follow-up",
                 strategic_value_type="partner")
    elif archetype == "rival":
        c.update(job_title=rng.choice(AGENCY_LEADER_TITLES), relationship_type="connector",
                 reactivation_quality="high", narrative=narrative("rich"),
                 favors_and_referrals="Swapped referrals twice", strategic_value_type="referral")
    elif archetype == "vendor":
        c.update(job_title=rng.choice(["Executive Producer", "Managing Partner"]),
                 relationship_type="client", engagement_shape="vendor_serves_client",
                 has_billing_relationship=True, revenue_total=float(rng.randint(5, 40) * 1000),
                 project_count=rng.randint(2, 6), reactivation_quality="high",
                 narrative=narrative("rich"), unfinished_threads="Open invoice question")
    elif archetype == "crew":
        c.update(job_title=rng.choice(["Senior Colorist", "Post Producer", "Freelance Editor"]),
                 relationship_type="connector", reactivation_quality="medium",
                 narrative=narrative("some"), favors_and_referrals="Recommended a sound mixer")
    elif archetype == "marketplace":
        c.update(job_title=rng.choice(["Account Manager", "Category Manager"]),
                 relationship_type="prospect", reactivation_quality=rq, narrative=narrative(rich))
    elif archetype == "newsletter":
        c.update(job_title="Editor", relationship_type="connector",
                 engagement_shape="newsletter", reactivation_quality="medium")
    elif archetype == "cold":
        c.update(job_title=rng.choice(LEADER_TITLES), relationship_type="prospect",
                 engagement_shape="cold_one_sided", reactivation_quality="low",
                 narrative=narrative("thin"))
    elif archetype == "connector":
        c.update(job_title=rng.choice(["Advisor", "Board Member", "Investor"]),
                 relationship_type="connector", reactivation_quality=rng.choice(["high", "medium"]),
                 narrative=narrative(rich), strategic_value_type="connector")
    elif archetype == "deadend":
        c.update(job_title=rng.choice(["Office Manager", "Analyst"]),
                 relationship_type="connector", reactivation_quality="low")
    elif archetype == "agencybuyer":
        c.update(job_title=rng.choice(AGENCY_LEADER_TITLES), relationship_type=rel,
                 reactivation_quality=rq, narrative=narrative(rich),
                 has_billing_relationship=rel == "client" and rng.random() < 0.5)
    elif archetype == "freelancer":
        c.update(job_title="Freelance Strategist", relationship_type="connector",
                 reactivation_quality="medium", narrative=narrative("some"))

    days_ago = rng.choice([rng.randint(20, 180), rng.randint(200, 1400)])
    c["last_interaction_date"] = (AS_OF - timedelta(days=days_ago)).isoformat()
    if rng.random() < 0.08:  # moved on since the last conversation
        c["last_touch_company"] = company(kind)[0]
    c["past_positions"] = positions(rng.choice([0, 1, 2, 3, 4, 5]))
    funcs = ["marketing", "brand", "creative"]
    c["signals"] = signals(fresh, funcs)
    if rng.random() < 0.08:
        c["sub_relationship_type"] = "cc-only"
    roll = rng.random()
    if roll < 0.05:
        c["do_not_contact"] = True
    elif roll < 0.13:
        c["email_status"] = rng.choice(["not_found", "risky"])
    return c


MIX = {
    "brand-side": {"buyer": 70, "exec": 25, "enterprise": 8, "smallbrand": 15, "platform": 14,
                   "rival": 14, "vendor": 12, "crew": 10, "marketplace": 14, "newsletter": 10,
                   "cold": 15, "connector": 20, "deadend": 20},
    "agency-side": {"agencybuyer": 80, "inhouse": 40, "platform": 10, "vendor": 8,
                    "freelancer": 12, "newsletter": 8, "cold": 12, "connector": 15,
                    "deadend": 15},
}


def build_history(client_id: str, contacts: list) -> dict:
    """Delivered suggestions, reach-outs and bad reports, shaped per client.

    The brand-side client acts on most suggestions (enough history to learn).
    The agency-side client rarely does, so its evidence must stay silent.
    """
    by_arch: dict = {}
    for c in contacts:
        by_arch.setdefault(c["_arch"], []).append(c["id"])
    if client_id == "brand-side":
        delivered = rng.sample(by_arch["buyer"], 30) + rng.sample(by_arch["exec"], 8) \
            + rng.sample(by_arch["marketplace"], 8) + rng.sample(by_arch["cold"], 6)
        reached = [i for i in delivered[:38] if rng.random() < 0.85]
        bad = delivered[38:46]
    else:
        delivered = rng.sample(by_arch["agencybuyer"], 30) + rng.sample(by_arch["inhouse"], 10)
        reached = delivered[:4]
        bad = delivered[30:32]
    return {"delivered_ids": delivered, "reached_out_ids": reached, "bad_contact_ids": bad}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    contacts, history = [], {}
    used: set = set()
    n = 0
    for client in CLIENTS:
        rows = []
        for arch, count in MIX[client["client_id"]].items():
            for _ in range(count):
                n += 1
                row = make_contact(f"c{n:04d}", client["client_id"], arch, used)
                row["_arch"] = arch
                rows.append(row)
        rng.shuffle(rows)
        history[client["client_id"]] = build_history(client["client_id"], rows)
        for r in rows:
            r["archetype"] = r.pop("_arch")
        contacts.extend(rows)
    (OUT / "clients.json").write_text(json.dumps(CLIENTS, indent=2) + "\n")
    (OUT / "contacts.json").write_text(json.dumps(contacts, indent=1) + "\n")
    (OUT / "history.json").write_text(json.dumps(history, indent=2) + "\n")
    (OUT / "meta.json").write_text(json.dumps({"as_of": AS_OF.isoformat(), "seed": SEED}) + "\n")
    print(f"wrote {len(contacts)} contacts for {len(CLIENTS)} fictional clients to {OUT}")


if __name__ == "__main__":
    main()
