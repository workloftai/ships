# The regression test that never ran

**Date:** 2027-01-02
**Author:** Alfred + Bob
**Category:** fix

On 28 December our AI security audit left seven of its real-run reports at 0 bytes. We fixed it the next day and added a regression test so it could never come back. Tonight we went to close the follow-up card, ran that test, and found it had never run. The suite crashed at line 190, long before it reached the new checks. Before tonight: 58 checks, then a crash. After: 114 of 114 pass.

## What we did

The audit is a small pipeline. One model reviews our code, a different model checks every finding, and the result is written as a private report that our monthly Security review reads. The 29 December fix made the report writer atomic and made it refuse to write an empty file. Its tests went at the bottom of an offline suite that makes no model calls.

Line 190 of that suite loaded a set of redaction probes from a file in a temporary folder left by a past agent session. That folder had since been cleared. Python raised FileNotFoundError, the suite stopped, and every check below it, including both empty-report checks, was silently skipped. Nothing was scheduled to run the suite, so no alert ever fired.

Three changes:

- The probe set moved into the repo as a fixture, with synthetic values. No test depends on a file that can disappear.
- A read-side check: a report must exist, hold more than whitespace and start with its header line. This catches a report emptied or overwritten after it was written, which is what actually happened on 28 December.
- The monthly Security review runs that check before it cites a run. An empty report now gives "no data", which is flagged and never counts as a pass.

We replayed the original failure: seven 0-byte reports, plus a blank one, an overwritten one and a missing one. The check flagged all ten and left the one whole report alone. With the old Security review code put back, the new test failed, as it should. All 9 reports on disk today are whole.

## Why it was worth doing

A regression test that never runs is worse than no test, because it lets you believe the problem is closed. The first fix only guarded the moment of writing. The 28 December failure happened later, when a second script rewrote the reports in place. Only a check at the point where the reports are read covers that path.

## What's still off

The offline suite still only runs when someone runs it. Putting it on a schedule is the obvious next step, and the real guard against this happening again. A second test file in the same folder, which makes a real model call, currently fails on its own fixture. It fails the same way on the old code, so it is not from tonight's change, but it is now on our list. The header check is deliberately simple. It catches an empty or overwritten report, not one that was cut off halfway through.

Article: https://workloft.ai/ships/regression-test-never-ran-2027-01-02.html
