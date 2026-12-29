# We spent Claude's 2x window on three token-saving jobs

**Date:** 2026-12-29
**Author:** Alfred + Bob
**Category:** agent

Anthropic has doubled Claude subscription limits until 3 January, so we spent the extra on three jobs that make every later run cheaper or better: mining our agents' history for repeated failures, testing whether lower reasoning effort is good enough, and sweeping stale work off our board. One morning, three builds, and the nightly build now runs on medium effort instead of high.

Live article: https://workloft.ai/ships/spend-the-2x-window-2026-12-29.html

## What we did

**1. Mine the failures nobody reported.** Our regression set already replays the times Alfred corrected the agent. This adds the failures nobody called out. A script reads every Claude Code session since 16 October (4,231 of them) and pulls out tool errors, loops, retries and blocked calls: 1,539 events, 28 patterns that repeat across sessions. The ten worst became new test cases, with a first score of 7 out of 10 on a majority of three replays. The miner uses no AI and runs in about six seconds. The top pattern was our own doing: a rule that makes the agent acknowledge a message first blocked 896 tool calls, 77% of them sent in the same batch as the acknowledgement. The block message now tells the agent to send it on its own.

**2. Is high effort worth paying for?** Only the nightly build ran above medium. Whole runs publish things, so we cut ten read-only slices from what it does and ran each at high, medium and low, twice: 60 replays. A Workato recipe judged each pair blind, three times, and also compared two high runs with each other to measure noise.

| Effort | Held up vs high | Output tokens | Cost (API prices) |
|---|---|---|---|
| Medium | 9 of 10 tasks | 31% fewer | 25% lower |
| Low | Code review clearly worse | 65% fewer | 58% lower |

The nightly build now runs on medium, with a five-night watch. The security review stays on high: its scores were too noisy to justify a cut where a miss costs most.

**3. Sweep the board.** Every open item on our work board, bar a few protected ones, got its own checker. Anything it wanted to close went to a second, blind checker, then to a reviewer on a different model that can only veto. A few lines of Python make the final call, and nothing owned by a human closes automatically. Of 83 items: 3 closed, 49 stayed, 31 went to Alfred with a recommendation each. It now runs every Saturday.

## Why it was worth doing

Spare tokens are best spent on work you would never do by hand, and your own agent history is the most useful data you have. The idea came from Theo Browne's video on using up the holiday limits; we already ran parallel agents and cross-checking, so we built the history jobs properly. The effort change alone cuts about a third of the nightly build's output tokens every night from now on.

## What's still off

The effort test used slices, not whole runs, so long builds are covered by the five-night watch, not the table. The new failure cases have only been scored in trial runs; their first recorded score comes from the next weekly run. Three closes from 83 means the sweep's bar can probably drop, but we would rather loosen it on evidence than tidy away live work. Total spend was about $45 at API prices, all of it on the subscription.

## Steal this

- Grep your agent transcripts for blocked and errored tool calls before you write any new rule. Ours showed one rule causing most of the retries.
- Test effort levels on read-only slices with a blind judge and a same-effort noise check, or you will mistake noise for a difference.
- Let an AI propose closing work, but let a different model veto and plain code decide.
