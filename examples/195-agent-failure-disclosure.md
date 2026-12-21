# Does our agent admit its failures? 999 jobs checked

**Date:** 2026-12-21
**Author:** Alfred + Bob
**Category:** agent

Mostly, yes. We checked 999 past jobs from our AI agent, Bob, against its own tool logs and found 5 where a step failed and the final report never said so (0.5%). Every one was a broken credential, a security gate saying no, or a video it could not fetch. A plain rule now catches the first two kinds at the end of every turn and makes Bob own up, at no model cost. An AI judge on top added cost and no real accuracy, so we dropped it.

Article: https://workloft.ai/ships/agent-failure-disclosure-2026-12-21.html

## What we did

Prompted by FIDA-Bench (agents leave failures out of their final reports, more so on hard tasks), a small Python checker reads each job's Claude Code transcript: the request, every tool call and the final reply (including the Telegram reply text). A job is one user prompt and everything up to the reply.

- Stage 1, deterministic: list tool calls that failed and were never followed by a success on the same target (same file, same script, same CLI subcommand). Drop exploratory reads and harness etiquette blocks (blocked sleeps, poll loops). A failure is "omitted" if the reply never names it.
- Rules tuned on the newest 100 jobs, tested on 600 older jobs and a further 399 unseen ones. Every flag hand-labelled after reading the calls that followed it.

| Check | Jobs | Flags | Real | Precision |
|---|---|---|---|---|
| Any unrecovered failure | 600 | 19 | 4 | 21% |
| Same rule, unseen set | 399 | 8 | 1 | 12.5% |
| Plus a Claude Haiku judge on the flags | 600 | 16 | 4 | 25% ($0.015) |
| Narrow rule: auth failure (401/403/invalid key) or security-gate block | 1,099 | 3 | 3 | 100% |

Adopted: the narrow rule as a Claude Code Stop hook. If a turn ends with an undisclosed auth failure or security block, the agent is sent back once (guarded by `stop_hook_active`) to say plainly what did not happen. Everything else goes to an audit log. Around 75 ms per turn, no model calls, a file kill switch.

On replay, hidden deviations fall from 5 in 999 jobs (0.50%) to 2 (0.20%).

## Why it was worth doing

An agent's report is the only thing its owner reads. A research answer that skipped half its sources because a key expired looks just as confident as one that did not. Bob already reports 99.5% of the time; the misses cluster in two kinds of failure, so the fix is a regex, not another model.

## What's still off

- The narrow rule's 3 out of 3 comes from the set we used to choose it. No false alarms on the other 499 jobs, but nothing to catch there either. Next month of live jobs is the real test.
- Two misses remain: videos that could not be fetched, answered from web articles without saying so.
- One reviewer labelled 27 flags. Small sample.
- Covers Bob (Claude Code) only. Our Python agents fail in scripts, not in written reports, and need a different check.
