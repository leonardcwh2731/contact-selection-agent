# Changelog

What changed in the production selection logic, and why. Anonymised; this repo
is a clean re-implementation of the pattern.

## 2026-09-18: Buyer-fit gate and learning from client behaviour
Vendors were sitting near the top of several clients' lists. The data to catch
them was already on the row (extraction had labelled the relationship as "they
serve this client"), but nothing read it. Added the buyer-fit gate, ordered
relationship evidence → supplier lexicon → anti-ICP prose. In production, vendors
in each client's top 15 went from as many as 6 to 0. Added learning from three
histories (reached out, ignored, reported) with minimum samples.

## 2026-09-18: The anti-ICP rule switched itself off
One client's ideal-company prose said, in effect, "brands, not agencies". A
substring check for "agency" read that as "this client sells to agencies" and
disabled the anti-ICP demotion for that client. Nothing errored. Replaced the
substring test with a negation-aware check over every occurrence, stopping at
clause breaks.

## 2026-09-18: Generic role words can never be negative patterns
A client's bad-contact list was small, so an ordinary job word scored as
"significant" in it while being diluted in the larger reached-out set. Comparing
weights would have penalised that client's most common buyer title. A word with
any positive support is now dropped from the negative pattern, and common role
words are excluded outright.

## 2026-08-12: Selection agent introduced
The operator was scanning roughly 600 eligible contacts per client to pick 3 a day.
Added a deterministic 100-point score (ICP 40, history 30, network 20, signals 10)
that orders the pool without removing anyone. The agent was opt-in per client and
ran as the last step of the weekly maintenance run.

## 2026-08-12: Network counts distinct companies
An early version counted positions. Three promotions inside one employer looked
like broad reach. Now counts distinct past companies.

## 2026-06-01: Gapless rank over the reachable set
"Top 100" used to mean 100 raw rank rows, many of them unreachable or unsuitable.
The rank now runs continuously through A, B and C only, so the window always means
that many usable contacts.

## 2026-05-30: ICP checked before the "no opportunity" test
A contact that fit the client's ICP could still land in E if it was labelled a
connector with no visible opportunity. ICP is now checked first, so an ICP fit
never lands in E.
