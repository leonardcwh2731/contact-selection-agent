# Contact Selection Agent: ranks ~600 dormant contacts so the best 3 are on page one

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

## The problem

Every weekday each client gets 3 people from their own network to reconnect with. An operator was scanning about 600 eligible contacts per client by hand to pick those 3. Keyword ICP matching made it worse: it promoted the wrong side of the deal (software platforms the client integrates with, suppliers the client pays, rival agencies), because those companies use the same words as the client's buyers. Every client defines a good contact differently, and the ranking should learn from what each client actually does without over-learning from a thin history.

## What this does

- **Tiers** every contact A to E with fixed, explainable rules, and gives A, B and C one gapless rank.
- **Scores** each reachable contact out of 100 on ICP fit, relationship history, network reach and fresh signals (production weights 40/30/20/10), with a reason for every point.
- **Demotes** vendors, suppliers, newsletters and one-sided threads with a buyer-fit gate, without ever deleting them.
- **Learns** from the client's behaviour: who they reached out to, who they ignored, who they reported as a bad contact, with minimum samples so thin histories stay silent.
- **Plugs in** a per-client ICP strategy through a small registry, so "good" can mean different things for different clients.

## How it works

```mermaid
flowchart LR
    C["Contacts in Supabase<br/>Postgres<br/>enriched + extracted<br/>ICP + relationship<br/>labels by Claude<br/>Haiku"] --> T{Tiering}
    P[Client profile<br/>ICP + anti-ICP prose] --> S[ICP strategy<br/>registry]
    S --> T
    T -- "D: unreachable<br/>E: do-not-contact /<br/>no opportunity" --> X[Kept, not ranked]
    T -- "A / B / C" --> R[Gapless rank<br/>A then B then C]
    R --> SC["100-point score<br/>ICP 40 · history 30<br/>network 20 · signals<br/>10"]
    S --> SC
    SC --> BF["Buyer-fit gate<br/>evidence → lexicon →<br/>anti-ICP"]
    H["Client history<br/>reached / ignored /<br/>reported"] --> EV["Evidence<br/>min samples, per<br/>client"]
    EV --> ADJ[Learned adjustment]
    BF --> ADJ
    ADJ --> L["Scan list<br/>scored first, then<br/>unscored"]
    L --> PK["Operator / Claude<br/>Sonnet<br/>picks 3 + drafts<br/>emails"]
```

1. **Tiering.** Do-not-contact is E. An unverified email is D. Then the client's own ICP strategy splits the rest: an ICP client or prospect is A, a non-ICP past client is B, a non-ICP prospect is C. A connector is C if it carries a business opportunity (reactivation quality, referrals, open threads), else E. An ICP fit is checked before the E test, so it never lands in E.
2. **Score.** Four dimensions in the operator's priority order. Network counts *distinct* past companies, because three promotions at one employer open one account, not three. Signals only count when fresh and relevant to the person's job.
3. **Buyer-fit gate.** Vendor evidence from the relationship comes first, then a narrow supplier lexicon, then the client's anti-ICP prose read with a negation-aware test. "Must be a brand, not an agency" refuses agencies; "we sell to independent agencies" keeps them.
4. **Learning.** Reach-outs teach the positive pattern (job title and company words). Bad-contact reports teach the negative one. Ignored suggestions are a small nudge, applied only for clients who act on most suggestions.
5. **Scan list.** The score orders the pool. Contacts already suggested stay in cooldown. Anything that could not be scored drops below the scored block instead of mixing two scales.

The score itself is deterministic Python, no LLM. The language work sits upstream (Claude Haiku labels ICP fit and the relationship shape) and downstream (Claude Sonnet drafts the daily emails for the 3 picks). More detail: [docs/architecture.md](docs/architecture.md).

## Results in production

- Over 5,500 contacts delivered across 500+ daily digests.
- Vendors in each client's top 15 went from as many as 6 to 0 after the buyer-fit gate.

## Run it in 2 minutes

```bash
pip install -e . && python examples/run_demo.py
```

Real output from the synthetic fixtures (one of the two fictional clients):

```
==============================================================================
Lumenframe Studio (fictional)  ·  strategy 'brand_side'
  ICP: Mid-market consumer brands with in-house marketing teams, not agencies. Apparel, beverage, skincare and outdoor goods.
  Anti-ICP: Must be a brand. Not an agency, PR firm or production studio. Not the software platforms we integrate with.
  Tiers: A=104  B=9  C=84  D=23  E=27   (eligible pool after cooldown: 155)
  Learning: 35 reach-outs of 52 delivered (rate 0.67), 18 positive and 3 negative pattern words: category, harborline, marketplace

  Not-a-buyer contacts in the top 15:
    keyword ICP, no buyer gate            8
    keyword ICP + buyer gate              0
    client strategy + gate + learning     0

  Top 5 of the scan list (score orders the list; rank is the tier-first A-B-C order,
  which also counts contacts in suggestion cooldown):
   1.  98  Tier A · rank 1   Teresa Brown — Director of Content, Bramblewood Outdoor Goods
        icp         40/40  ICP level 1: creative/marketing leader at a consumer brand
        history     24/30  past paid or delivered work; high reactivation quality; some conversation history
        network     16/20  5 distinct past companies
        signals     10/10  recent move (promotion)
        evidence    +7.53  looks like contacts the client emails (goods, director, content)
   ...

  Strongest contact before the buyer gate (now #95 of 155, still in the pool):
  95.  15  Tier C · rank 140 Richard Stanley — Director of Agency Partnerships, Silverpine Commerce Cloud
        icp          0/40  not ICP: company type B2B
        history     15/30  high reactivation quality; some conversation history; unfinished threads
        network     16/20  4 distinct past companies
        signals     10/10  recent move (promotion)
        buyer_fit     -34  the client's anti-ICP refuses this kind of company (platform)
        evidence    +8.32  looks like contacts the client emails (director)
```

The other fictional client has only 4 reach-outs from 40 suggestions, so its learning layer stays silent and the ranking falls back to the four dimensions. All names and companies are generated by `scripts/make_sample_data.py` with a fixed seed.

## Design decisions

- **Rules, not an LLM.** The score is deterministic, so the same row always gives the same number and every point has a written reason. Trade-off: rules miss nuance a model would catch. See [decisions.md](docs/decisions.md#1-deterministic-scoring-no-llm).
- **Demote, never delete.** A vendor sinks below every buyer but stays in the pool. Trade-off: the operator still sees noise on the last pages, but a misclassification stays visible and fixable. See [decisions.md](docs/decisions.md#3-the-buyer-fit-gate-demotes-and-never-deletes).
- **Learning degrades to silence.** Minimum samples and a reach-rate floor mean a thin history changes nothing. Trade-off: new clients get no personalisation for weeks. See [decisions.md](docs/decisions.md#4-learning-has-minimum-samples-and-fails-to-zero).

## What I'd do next

- Learn from company category rather than raw company-name words. The demo shows the cost: a fictional company name ("harborline") becomes a negative pattern because it repeats among reported contacts.
- Track the operator's actual picks against the scan position, to measure how far down the list they still scroll.
- Calibrate the weights per client from that pick history instead of setting them by hand.

## Stack

Python 3.9+ (standard library only at runtime), Supabase Postgres via PostgREST (`adapters/supabase_store.py`), Anthropic Claude Haiku for upstream ICP classification (`adapters/claude_icp.py`; Claude Sonnet drafts the daily emails downstream), SQLite for local score persistence, pytest, ruff, Faker for fixtures. Mocks are the default; real adapters read keys from env (`.env.example`).
