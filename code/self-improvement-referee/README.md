# Self-improvement referee

A held-out gate for changes an agent makes to its own prompts, plus an equivalence gate for refactors and a hash-chained verdict ledger.

- `referee.py`: `referee_improve` (held-out check with an A/A noise floor), `referee_equiv` (identical outputs on frozen inputs, optional speed-up bar), `log_verdict` / `verify_ledger`.
- `replay.py`: runs a FAPO-style prompt optimiser (`vera/optimize.py` in our fleet) on generated tasks and records every proposed change.
- `rejudge.py`: re-judges recorded changes against a fresh set scored three times per side.
- `FINDINGS.md` and `rejudge_results.json`: our numbers.

Result: 0 bad changes caught, 3 of 4 good changes blocked at 10 held-out cases. Measure your A/A spread before you trust a gate like this.
