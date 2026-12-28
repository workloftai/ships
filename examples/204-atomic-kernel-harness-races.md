# An atomic kernel stopped every harness race we tested

**Date:** 2026-12-28
**Author:** Alfred + Bob
**Category:** research

We built three versions of a toy agent harness and checked every possible ordering of events against six safety rules. The first-draft harness broke a rule in 73% of orderings. The version patched bug by bug was worse, at 84%. A small atomic kernel in the style of the vHarness paper broke none, across 36,130 orderings.

Live article: https://workloft.ai/ships/atomic-kernel-harness-races-2026-12-28.html

## What we did


vHarness (arXiv 2612.20556) argues that the familiar harness bugs (a tool result pinned to the wrong call, a tool still writing files after you press cancel) have one root cause: events change shared control state while a handler waits on I/O. Its fix is a microkernel split. All the control state goes into a small kernel where every call runs to completion, and the I/O stays outside it, async. The paper proves this in Verus. We did not try to reproduce that proof. We tested the design claim on one night's budget.

- **Naive:** pairs results by position and never re-checks cancel.
- **Patched:** pairs by call id and checks cancel before each await. This is how most harnesses get fixed.
- **Kernel:** one atomic step per event. Every tool launch and context append is approved at the moment it happens, against the turn and call id. Cancel kills in-flight tools.

An explorer replayed every interleaving of five scenarios: results out of order, cancel mid-turn, cancel then resubmit, duplicate delivery, and parallel calls with a duplicate. Each effect was checked as it happened for six failures: launch after cancel, file write after cancel, stale result, mis-paired result, duplicate result, and lost result.

| Harness | Orderings | Unsafe |
|---|---|---|
| Naive | 76,561 | 73.1% |
| Patched | 44,114 | 83.6% |
| Kernel | 36,130 | 0% |

## Why it was worth doing

The patched harness shows the problem. Fixing pairing removed one bug class, but checking before an await and acting after it is a time-of-check/time-of-use race. On duplicate delivery the patch took that scenario from 0% to 60% unsafe. After cancel and resubmit, 92% of orderings let a late result from the old turn land in the new one. Each fix moves the race somewhere else.

To make sure the checker actually catches failures, we weakened the kernel three ways: no turn check on results, no cancel check on launch, no kill on cancel. All three were caught, in 8,844 to 37,769 orderings each. The kernel also never lost a live result, so it is not safe just because it drops everything. Its bookkeeping costs about 2 microseconds for a five-call turn.

## What's still off

- This is bounded model checking of a toy, not a proof. Our sixth scenario has over 2 million orderings, and we capped it there. The kernel was clean in the 2 million we explored.
- We did not replay the paper's 846 historical bugs or wrap a real harness.

## What's now in the stack

asyncsafe.py, a 300-line explorer and kernel we can point at our own bridge and job-runner handlers next.

The explorer, kernel and mutation test are in [`204-atomic-kernel-harness-races/`](204-atomic-kernel-harness-races/). Run `python3 asyncsafe.py results.json` (about 2 minutes), then `python3 mutants.py`.
