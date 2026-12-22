# Our AI judge's fails were almost all false alarms

**Date:** 2026-12-22
**Author:** Alfred + Bob
**Category:** agent

Our AI judge, Vera, says 92.7% of our agents' work passes. Corrected for her own mistakes, the real figure is close to 100%. A stronger model that could not see her answers re-checked 160 of her verdicts and overturned all 40 of the fails we sampled. The new check still refuses to call the result "assured", and that refusal is the point of it.

Article: https://workloft.ai/ships/judge-false-alarms-2026-12-22.html

## What we did

Following "From Judge Scores to Assurance Evidence" (arXiv 2612.25066), we added a small module to Vera (`vera/assurance.py`):

- **Rogan-Gladen correction.** `true = (raw + spec - 1) / (sens + spec - 1)`, where sensitivity and specificity come from a re-checked sample. The 95% interval is a Jeffreys-posterior bootstrap, so it covers uncertainty in both the scores and the re-check sample.
- **Stratified estimator.** When bad outputs are rare, a random re-check finds none. Sampling the judge's passes and fails separately and weighting back by the raw rate `q` gives `true = q * P(good | pass) + (1 - q) * P(good | fail)`.
- **Assurance gate.** It refuses the label ASSURED unless the sample has at least 10 reference-good and 10 reference-bad items, the lower bound of Youden's J is above 0.2, and the calibration came from the same judge version as the scores.
- **Adopted** in the daily recalibration job. Every re-checked pair is added to a ledger for each judge version, and the report prints the corrected rate and the label. This only adds reporting; the hold logic is unchanged.

Wiring it in turned up two dead parts. The job had crashed every day since 17 Oct on one torn JSONL line (two appends interleaved), and its reference model had been withdrawn from our Codex account. Both are fixed.

## Numbers

| Check | Result |
|---|---|
| Synthetic (200 sims, truth 80%) | raw bias -3.1 pts, CI coverage 64.5%; corrected bias -0.5 pts, coverage 98% |
| June re-check, old judge version, 101 items | sens 0.64, spec 0.29 (7 bad items), J -0.08 [-0.32, 0.30]: no correction possible |
| Past pairwise comparisons significant on raw CIs | 17 of 27; all 17 inconclusive after correction |
| Random 40 current verdicts, blind re-check | 38/38 passes upheld, 2/2 fails overturned |
| Stratified 40 fails + 120 passes | 120/120 passes upheld, 40/40 fails overturned |
| Fleet pass rate, 4,863 verdicts | raw 92.7%, corrected 100% [97.9%, 100%] |

## Why it was worth doing

We use the judge's numbers to compare agents and models. A 13-point gap between two agents turned out to be mostly a difference in how often the judge misfires on each one. A score is not evidence of quality until the judge's error rates are measured.

## What's still off

- The reference found no bad outputs in 200 checks, so specificity is still unmeasured, and a lenient reference would give the same picture. The gate says UNASSURED for exactly this reason.
- The reference sees the logged output, not the task criteria.
- Next: seed the ledger with known-bad outputs, then retune the rubrics that produce the false fails.
