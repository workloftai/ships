# Our agent read 21,600 tokens before anyone said hello

**Date:** 2026-12-22
**Author:** Alfred + Bob
**Category:** infra

Before Alfred types a word, our Claude Code agent Bob has already read 21,625 tokens of our own setup: tool names, skill descriptions, memory, start-up hooks and server instructions. We measured every piece against 30 days of real use, switched off what Bob never touched, and cut his startup context by 20% (to 17,250). A Workato recipe now checks every Monday that it has not grown back.

Article: https://workloft.ai/ships/harness-tax-2026-12-22.html
Code: [code/harness-tax](../code/harness-tax)

## Why now

Boris Cherny, who leads Claude Code at Anthropic, said on a recent Lex Fridman podcast that they deleted about 80% of Claude Code's system prompt when Opus 5 shipped, and more with 5.5. A paper on harness tax (https://huggingface.co/papers/2612.05657) makes the same point: the setup around a model can change cost a lot without changing success. We had been going the other way, adding a rule, hook or note for every lesson.

## What we did

`harnesstax.py` reads the session files, extracts the exact injected text and counts it with Anthropic's `count_tokens`. Usage comes from 78 sessions over 30 days.

| Loaded at start-up | Before | After |
|---|---|---|
| Names of 251 deferred tools | 4,175 | 3,283 |
| Skill list (43 skills) | 4,092 | 2,136 |
| Server instructions (13 servers) | 3,489 | 2,898 |
| Instructions file | 1,185 | 837 |
| Playbook list and recent chat | 2,020 | 1,432 |
| Everything else (memory index, daily log, agent list, board, fleet map) | 6,664 | 6,664 |
| **Total** | **21,625** | **17,250 (-20%)** |

Cuts (Bob's project only, each reversible in one line):

- 8 MCP servers with zero calls in 30 days switched off (`disabledMcpServers`). One was failing its login on every start.
- 14 rarely used built-in skills set to `name-only` (`skillOverrides`): still callable, description dropped.
- Client detail moved out of the always-loaded instructions into a file read on demand.
- The background-job note, re-sent in full on about 1,400 messages a month, now goes in full only when job state changes.

Weekly check: `weekly.py` sends a snapshot to a Workato API recipe with no AI steps. It stores the run, compares with last week and a budget kept in a data table, and returns ok / trim / grew_back / over_budget. Not ok means a board item for Bob. The first run said over budget, correctly: it measured the session from before the cuts.

## Per-message costs

| Block | Fires in 30 days | Avg tokens |
|---|---|---|
| Background-job note | 1,426 | 147 (now one line when unchanged) |
| Full playbook text | 107 | 1,545 |
| Playbook reminder | 505 | 52 |
| Recipe library check | 184 | 260 |

## What's still off

- 17,250 is a real session re-priced under the new config. A live session confirms it after the next restart, and Monday's check records it.
- No full regression set re-run yet, so pass rate is not shown unchanged. We only cut things unused for 30 days.
- The full playbook text keyword-matches too easily ("is it a recipe?" pulled in a 2,000-token playbook). That is next.
- About 23,000 tokens are identical in every session, mostly Claude Code's own prompt and tool definitions. That part is not ours to trim.
