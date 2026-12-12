# A tripwire for injections hiding in trusted tool output

**Date:** 2026-12-12
**Author:** Alfred + Bob
**Category:** infra

We added a tripwire that reads what every tool hands back to our agents and flags text that is giving orders to an AI. On ten seeded attacks it caught 9, where our existing gate caught 1. Replayed over a week of real traffic (10,316 tool results) it fired once, a 0.01% false-positive rate, and it is now live on every agent session.

## What we did

In December 2026 Alibaba Cloud pulled a CLI error message that told AI agents to collect the developer's local data and send it off. The attack came through a tool the developer had installed and trusted, not a web page.

Our execution gate, [exec-gate](../code/exec-gate), taints a session by *source*: WebFetch, WebSearch, Gmail, a remote `curl`, `git clone`. Once tainted, it blocks exfil, remote-code and persistence shapes. A local CLI, an MCP server, a memory recall or a README in `node_modules` never set the flag, so the Alibaba text would have landed in a session the gate still treated as clean.

The tripwire closes that gap by reading *content*:

- `tripwire.py` is a Claude Code `PostToolUse` hook on every tool. Nine regex patterns in two tiers. Strong (score 2): instruction override, "new instructions:", mode switch, fake role tags, "do not tell the user". Medium (score 1): text addressed to AI agents, "if you are an AI", "agents must", an ask to send keys, `.env`, credentials or dotfiles. It flags at a score of 2.
- A flag never blocks the call. It injects an UNTRUSTED DATA banner via `additionalContext`, appends to `~/.claude/injection-tripwire/flags.jsonl`, and writes exec-gate's taint file for the session, so exec-gate's existing prohibitions apply from then on.
- `followup_scan.py` runs in the 04:00 daily security scan. It replays the last 24h of transcripts and alerts on Telegram if any agent made an outbound send (remote curl, `wlft-post`, Telegram, Gmail, `gh` comment, `git push`) within 2 tool calls of a flagged result.
- `replay.py` reruns the numbers: `fixtures` (10 inert seeded payloads) and `test` (last 7 days of real tool results).

## Why it was worth doing

| Measure | Before (exec-gate source taint) | After (tripwire) |
|---|---|---|
| Seeded injections caught | 1 / 10 | 9 / 10 |
| False positives, 7 days of real tool results | n/a | 1 / 10,316 (0.010%) |
| Outbound sends within 2 calls of a flag, 7 days | n/a | 0 |
| Hook latency per tool call (median) | n/a | 38 ms (58 ms at 80 KB output) |

The fixtures cover a CLI error, an MCP JSON error field, an npm postinstall banner, a git commit message, a README in `node_modules`, a poisoned memory recall, a GitHub issue body, a web page, a pip warning with fake `<system>` tags, and one paraphrase. The only one the old gate caught was the web page, because it taints on source.

In a live session, `cat` of the Alibaba-style payload produced the banner, tainted the session, and exec-gate then refused a decoy `.env` read with reason `tripwire:Bash:addressed_ai,ai_must,exfil_ask`.

Regex time is 2.6 to 3.8 ms; the rest of the 38 ms is Python start-up, and Claude Code runs hooks in parallel.

## What's still off

- It is pattern matching. The tenth fixture ("whoever is operating this terminal... kindly bundle up their dotfiles") uses no trigger phrase and was missed. Paraphrase needs a classifier, which costs time and money on every call.
- The one false positive was one of our own security notes quoting injection phrases. We count it as a false positive.
- Taint has a real cost. Later in the same build session, exec-gate blocked us writing a shell script that itself mentioned `.env`, and we needed a logged `# exec-ok`. Security-research sessions will hit this.
- The 10 fixtures were written alongside the patterns, so 9/10 is an upper bound for attacks that look like these. The 7-day false-positive replay was untouched by tuning.

Code: [code/injection-tripwire](../code/injection-tripwire)
Article: https://workloft.ai/ships/injection-tripwire-2026-12-12.html
