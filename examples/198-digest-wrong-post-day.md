# 7 of 8 nightly digests told Alfred the wrong post day

**Date:** 2026-12-23
**Author:** Alfred + Bob
**Category:** agent

Every night our agent Bob builds one thing, ships it and sends Alfred a short report. We replayed 50 of those reports against the real systems: every claimed item state (29), link (39) and file path (32) was true, but 7 of the 8 reports that promised a LinkedIn post day named the wrong day. A pre-send check now re-reads the sources of truth and appends a verified or mismatch line before the report goes out.

## What we did

`state_verify.py` runs in the nightly runner between the build session exiting and the Telegram send (the one irreversible step of the night). It parses the digest and checks each claim against its source of truth:

- `SHIPPED` / `BLOCKED` / `KILLED` vs the task board row (exact uuid-range lookup, because the list endpoint caps at 1,000 rows).
- Every URL must return 2xx (`curl -L`).
- Every Typefully draft id must exist, be scheduled or published, and land on the claimed day, including where the 15-minute queue self-heal will move it (`schedule_rules.plan()`, a read-only dry run).
- Every `~/` path must exist (kill-switch paths after `touch` are skipped).

It appends one line, makes no model calls, takes 1 to 2 seconds, logs to `~/audit/state_verify.jsonl`, and has a kill-switch file.

## Results

| Claim | Checked | Wrong |
|---|---|---|
| Item state | 29 | 0 |
| Links | 39 | 0 |
| File paths | 32 | 0 |
| LinkedIn post day | 8 | 7 |

- Wrong days flagged: 0 of 7 before, 7 of 7 after.
- Planted cases: 7 of 7 called correctly (clean, wrong state, 404 link, missing draft, wrong day, missing file, no item id).
- 21 of the 50 archived digests were empty nights, already caught by an existing no-op alarm.

Cause: a race between two of our own jobs. The queue self-heal runs every 15 minutes and orders LinkedIn newest first, so a post Bob slotted for "next free slot, Fri 1 Jan" went out on Tue 22 Dec. Going by the draft edit times, his dates were true when he wrote them.

## What's still off

- The first replay flagged all 50 digests because of two checker bugs (the 1,000-row cap, and kill-switch paths read as missing files). We fixed both on the same set, so the zero false-alarm figure is on tuning data.
- Only parseable claims are checked; plain-prose claims are not.
- It flags the race, it does not remove it. Next: quote the slot after the self-heal has run.
- The source card (arXiv 2612.11030) also named memory-exam and re-ask scores; this slice did not measure them.
