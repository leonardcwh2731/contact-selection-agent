# Design decisions

## 1. Deterministic scoring, no LLM

**Decision.** The score is plain rules over columns that earlier pipeline steps
already wrote. No model call, no network call.

**Why.** The operator needs to see why a contact sits where it does and to spot a
wrong rule from the card. A rule-based score is reproducible (same row, same
number), costs nothing to run over the whole roster, and every point carries a
reason string.

**Trade-off.** Rules miss nuance. A model reading the full relationship narrative
would sometimes judge better. The language work happens upstream instead
(extraction labels the relationship shape), and the agent consumes those labels.

## 2. ICP is a per-client plug-in, and the generic fallback needs a role match

**Decision.** `icp_verdict` looks up a strategy in a registry by the client's
profile. Tiering and scoring both call it, so they cannot disagree. The generic
fallback requires the contact's role to match the target profile as well as the
company.

**Why.** "Agency" is a buyer for one client and a competitor for another. A
company-word match alone promoted platforms the client integrates with and rival
shops in its market, because they share the client's vocabulary. The
`keyword_naive` strategy is kept in the code only as a baseline; the demo shows how
many non-buyers it puts in the top 15.

**Trade-off.** Each new client with unusual targeting needs a small strategy
function. The fallback is stricter, so it misses some real buyers with odd titles.

## 3. The buyer-fit gate demotes and never deletes

**Decision.** A vendor, newsletter or cold one-sided contact loses points (vendor
34, newsletter 24, cold 20: the production values). It stays in the pool.

**Why.** Deleting would hide a misclassification and shrink thin rosters. A large
penalty is enough: the vendor penalty is larger than network plus signals
together, so a fresh hook cannot lift a vendor back up. Sources are ordered by
authority: relationship evidence first (who invoiced whom), then a narrow supplier
lexicon, then the client's anti-ICP prose.

**Trade-off.** The last pages still hold noise. The operator rarely scrolls there,
so that cost is small.

## 4. Learning has minimum samples and fails to zero

**Decision.** The positive pattern needs at least 8 reach-outs. Ignoring a
suggestion only costs points when the client acts on at least 25% of suggestions.
A word needs 3 supporting contacts. A word with any positive support, or a generic
role word, can never become a negative pattern. These are the production values,
except the 3-contact word support (production uses 2; raised here for the fixtures).

**Why.** Reach rates vary widely between clients. For a client who rarely reaches
out, "not reached" is a fact about their week, not a verdict on the contact. And a
bad-contact list is small, so ordinary job words look significant in it; without
the generic-word rule the agent would learn to bury the client's most common buyer
title.

**Trade-off.** New clients get no personalisation until their history fills in.

## 5. Negation-aware reading of the client's own prose

**Decision.** `mentioned_positively` checks every occurrence of a term and looks
back up to 60 characters, stopping at the previous clause, for words like "not",
"never", "avoid".

**Why.** A profile that said "consumer brands, not agencies" contains the word
"agency". A substring test read that as "this client sells to agencies" and
silently switched off the anti-ICP rule for that client. Nothing errored; vendors
just kept ranking high.

**Trade-off.** It is a heuristic, not a parser. Unusual phrasing can still fool it,
so the prose rule is the last of the three buyer-fit sources, not the first.

## 6. Tiers come from ICP and client evidence, not from a label

**Decision.** Not an ICP fit is C. An ICP fit is A only with client evidence
(billing, revenue or a delivered project) and a conversation in the last six
months; every other ICP fit is B. Evidence earned at a company the person has
since left does not count.

**Why.** The earlier rules trusted a "client" or "prospect" label and sent
connectors with no visible opportunity to E. Labels drift, and E hid reachable
people who were simply not buyers. Billing and delivered work are facts on the
row. A client who has been silent for half a year is a past client to win back,
which is exactly what the digest is for, so they sit in B rather than A.

**Trade-off.** A new ICP contact with no paid history waits in B even when the
relationship is warm, and a long-silent client loses the top tier. The score, not
the tier, orders the scan list, so a strong B contact can still be near the top.

## 7. Scored above unscored, never interleaved

**Decision.** The scan list puts every scored contact first, then unscored ones in
their previous rank order.

**Why.** A 0–100 score and a 1..N rank are different scales. Mixing them would put
an unscored contact in an arbitrary spot. A row that fails to score (bad data)
returns `score=None` with the error, instead of raising and stopping the run.
