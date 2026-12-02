# Architecture

In production the selection agent runs inside the nightly maintenance run (the weekly run,
plus the weekday runs for clients who turn that on), after the data it reads has been
refreshed (enrichment, relationship extraction, signal detection). It is opt-in per client. It reads
three things and writes one.

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    subgraph Inputs["Inputs"]
        CT["Contacts and<br/>relationship<br/>notes"]
        PR["Client's<br/>ideal buyer"]
        HI["Who the<br/>client wrote<br/>to, flagged"]
    end

    PR --> REG["Client's own<br/>buyer rules<br/>(or Claude)"]
    CT --> TIER["Sort into<br/>tiers A to E"]
    REG --> TIER
    TIER --> RANK["Rank A, then<br/>B, then C"]

    CT --> SCORE["Score out<br/>of 100"]
    REG --> SCORE
    CT --> BF["Push vendors<br/>down"]
    PR --> BF
    BF --> SCORE

    HI --> EV["Learn from<br/>past picks"]
    CT --> EV
    EV --> SCORE

    SCORE --> AG["Order the<br/>list to scan"]
    RANK --> AG
    HI -->|"skip recent<br/>picks"| AG
    AG --> OUT[("Save scores<br/>and reasons")]
    OUT --> PICK["Pick 3 and<br/>draft emails<br/>(Claude)"]
```

## Modules

| Module | Job |
|---|---|
| `models.py` | Flat dataclasses: `Contact`, `ClientProfile`, `ClientHistory`, `ScoreResult`. |
| `strategies.py` | Registry of per-client ICP strategies. `icp_verdict` is the only entry point, used by both tiering and scoring. Two fictional strategies ship (`brand_side`, `agency_side`), a safe `generic` fallback, and the `keyword_naive` anti-pattern kept as a baseline. |
| `tiering.py` | `assign_tier` (A–E precedence), `client_evidence` (billing, revenue or a delivered project, earned at the current company), `assign_ranks` (gapless, tier first, id tie-break). |
| `scoring.py` | The four dimensions, each returning `(points, reason)`, and `score_contact`, which adds the buyer-fit penalty and the learned delta, then clamps to 0–100. Never raises. |
| `buyer_fit.py` | The vendor gate: relationship evidence, supplier lexicon, anti-ICP prose with negation. |
| `evidence.py` | Learns positive and negative word patterns from the client's own history, with minimum samples. |
| `text.py` | Tokeniser and `mentioned_positively`, the negation-aware mention test. |
| `agent.py` | `rank_pool` ties it together; `scan_order` puts scored contacts first. |
| `store.py` | `SelectionStore` protocol, an in-memory store loaded from fixtures (default), and a SQLite score sink. |
| `adapters/supabase_store.py` | Real `SelectionStore` over Supabase Postgres (PostgREST, paginated with `Range`, upsert for scores). Env: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`. |
| `adapters/claude_icp.py` | Claude Haiku ICP classifier (Anthropic Messages API, short example prompt) and a rule-based mock (default). Env: `ANTHROPIC_API_KEY`. |

## Data flow for one contact

1. `assign_tier` returns `E` for do-not-contact and `D` for an unverified email before any ICP work. A reachable contact who is not an ICP fit is `C`. An ICP fit is `A` with client evidence and a conversation in the last 183 days, otherwise `B`.
2. `icp_verdict` dispatches to the client's strategy. A strategy error becomes a non-ICP verdict with the error in the reason, so one bad plug-in cannot stop a run.
3. Only A, B and C contacts are scored. D and E keep a tier and a reason but no rank and no score.
4. `score_contact` sums the four dimensions, subtracts the buyer-fit penalty, adds the evidence delta, clamps to 0–100, and keeps every reason.
5. `rank_pool` drops contacts in suggestion cooldown (already delivered) from the scan list, but uses them as learning evidence.

## What runs where in production

In production the inputs live in Supabase Postgres and the agent is one step of the nightly
maintenance package. It runs after every step that refreshes the data it reads (the
steps after it only rebuild the dashboard, back up and record outside events), so the
ranking never lags the data. `tiering.py` follows production's current tier rules; the
small differences that remain are listed in the README section "Where the demo differs
from production". This repo replaces the database with
an in-memory store and SQLite, and the refresh steps with fixtures.
