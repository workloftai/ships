# Referee gate for agent self-modifications: findings (14 Dec 2026)

Card: 6d02267b, "Fleet build: Independent referee gate for agent self-modifications".
Source: arXiv 2612.11567 (verifier-gated promotion), 2612.12838 (RSI-Exam, hidden inputs).

## What was built
- `referee.py`: two gates plus an append-only, hash-chained JSONL ledger (`verify_ledger` detects edits).
  - `referee_improve`: scores OLD and NEW on a held-out split the proposer never saw. v2 adds an
    A/A noise floor: OLD is scored 3 times, and NEW must beat OLD by more than OLD's own spread.
  - `referee_equiv`: differential replay for refactors; outputs must match exactly on frozen
    inputs, with an optional minimum speedup.
- `replay.py`: runs the live Vera FAPO optimiser loop (`vera/optimize.py`, same attribute,
  propose and keep-if-tuning-improves logic, same Ruby routes, deepseek-v4-flash task model)
  on 4 character-level tasks x 2 seeds x 3 rounds, recording every proposed prompt change.
- `rejudge.py`: re-judges the 24 recorded changes; "truth" = a fresh 20-case set scored
  3 times per side (60 judgements a side).

The optimiser keeps no history, so the "historical" changes were regenerated tonight by the
real optimiser code. Splits: 6 tuning, 10 held-out, 20 fresh.

## Numbers
24 proposals. The existing rule (keep if tuning score rises) kept 4.

| change | truth old -> new | single-pass referee | noise-floor referee |
|---|---|---|---|
| letters/1 r1 | 50.0 -> 61.7 | reject | reject |
| letters/2 r1 | 46.7 -> 56.7 | reject | reject |
| nth/1 r2 | 35.0 -> 43.3 | reject | reject |
| nth/2 r1 | 16.7 -> 31.7 | reject | accept |

- All 4 changes the old rule kept were real gains on fresh data (+8 to +15 points).
- Known-bad changes caught: **0** (there were none among the kept ones to catch).
- False rejects of good changes: **4/4** (single-pass), **3/4** (noise-floor).
- Standing alone, the noise-floor referee accepted 4 of 24; 2 of those were confirmed
  regressions (vowels 100 -> 70.4, reverse 55.6 -> 37.0). The tuning check had already
  rejected both. Two independent small splits beat one.
- A/A noise floor at n=10: median 10 points, max 30. The same prompt re-scored on the same
  10 cases moved by up to 3 cases. Any keep/reject call on 10 cases is mostly noise.
- Ledger: 57 verdicts, chain intact; a one-field edit breaks `verify_ledger`.

## Verdict: not adopted
Card target was ">= 1 known-bad caught, 0 false rejects". Measured: 0 caught, 3 false rejects.
Nothing was wired into `vera/optimize.py`; the fleet is unchanged.

## What would make it work
1. Held-out sets big enough to beat the noise floor: at 10-point A/A spread on n=10, expect
   roughly 40+ cases before a 10-point gain is distinguishable.
2. Keep the tuning check AND add the held-out check (never replace one with the other).
3. Log every optimiser proposal to the ledger anyway: today the optimiser has no audit trail.
