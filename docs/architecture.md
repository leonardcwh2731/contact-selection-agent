# Architecture

The selection agent runs once per client per week, after the data it reads has
been refreshed (enrichment, relationship extraction, signal detection). It reads
three things and writes one.

```mermaid
flowchart TD
    subgraph Inputs
        CT["contacts · Supabase<br/>Postgres<br/>title, company,<br/>relationship_type,<br/>engagement_shape,<br/>narrative,<br/>past_positions,<br/>signals,<br/>email_status"]
        PR["client profile ·<br/>Supabase Postgres<br/>strategy key, ICP<br/>prose,<br/>anti-ICP prose, size<br/>band"]
        HI["client history ·<br/>Supabase Postgres<br/>delivered ids,<br/>reached-out ids,<br/>bad-contact ids"]
    end

    PR --> REG["strategies.py<br/>registry →<br/>IcpVerdict<br/>rules, or Claude<br/>Haiku adapter"]
    CT --> TIER[tiering.py<br/>assign_tier]
    REG --> TIER
    TIER --> RANK["tiering.py<br/>assign_ranks:<br/>gapless A→B→C"]

    CT --> SCORE[scoring.py<br/>score_contact]
    REG --> SCORE
    CT --> BF[buyer_fit.py<br/>penalty + reason]
    PR --> BF
    BF --> SCORE

    HI --> EV[evidence.py<br/>build_evidence]
    CT --> EV
    EV --> SCORE

    SCORE --> AG["agent.py<br/>rank_pool →<br/>scan_order"]
    RANK --> AG
    HI -->|cooldown| AG
    AG --> OUT[(scores + breakdown<br/>Supabase / SQLite)]
    OUT --> PICK[Daily pick of 3<br/>Claude Sonnet drafts]
```

## Modules

| Module | Job |
|---|---|
| `models.py` | Flat dataclasses: `Contact`, `ClientProfile`, `ClientHistory`, `ScoreResult`. |
| `strategies.py` | Registry of per-client ICP strategies. `icp_verdict` is the only entry point, used by both tiering and scoring. Two fictional strategies ship (`brand_side`, `agency_side`), a safe `generic` fallback, and the `keyword_naive` anti-pattern kept as a baseline. |
| `tiering.py` | `assign_tier` (A–E precedence), `has_business_opportunity`, `assign_ranks` (gapless, tier first, id tie-break). |
| `scoring.py` | The four dimensions, each returning `(points, reason)`, and `score_contact`, which adds the buyer-fit penalty and the learned delta, then clamps to 0–100. Never raises. |
| `buyer_fit.py` | The vendor gate: relationship evidence, supplier lexicon, anti-ICP prose with negation. |
| `evidence.py` | Learns positive and negative word patterns from the client's own history, with minimum samples. |
| `text.py` | Tokeniser and `mentioned_positively`, the negation-aware mention test. |
| `agent.py` | `rank_pool` ties it together; `scan_order` puts scored contacts first. |
| `store.py` | `SelectionStore` protocol, an in-memory store loaded from fixtures (default), and a SQLite score sink. |
| `adapters/supabase_store.py` | Real `SelectionStore` over Supabase Postgres (PostgREST, paginated with `Range`, upsert for scores). Env: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`. |
| `adapters/claude_icp.py` | Claude Haiku ICP classifier (Anthropic Messages API, short example prompt) and a rule-based mock (default). Env: `ANTHROPIC_API_KEY`. |

## Data flow for one contact

1. `assign_tier` returns `E` for do-not-contact and `D` for an unverified email before any ICP work.
2. `icp_verdict` dispatches to the client's strategy. A strategy error becomes a non-ICP verdict with the error in the reason, so one bad plug-in cannot stop a run.
3. Only A, B and C contacts are scored. D and E keep a tier and a reason but no rank and no score.
4. `score_contact` sums the four dimensions, subtracts the buyer-fit penalty, adds the evidence delta, clamps to 0–100, and keeps every reason.
5. `rank_pool` drops contacts in suggestion cooldown (already delivered) from the scan list, but uses them as learning evidence.

## What runs where in production

In production the inputs live in Supabase Postgres and the agent is one step of a nightly
maintenance package. It runs last, after every step that refreshes the data it
reads, so the ranking is never a week stale. This repo replaces the database with
an in-memory store and SQLite, and the refresh steps with fixtures.
