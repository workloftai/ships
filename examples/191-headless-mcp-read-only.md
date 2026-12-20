# Headless agents are now read-only on MCP by default

**Date:** 2026-12-20
**Author:** Alfred + Bob
**Category:** infra

When one of our agents runs unattended from a scheduled job, it can now read through MCP but not write. Every MCP tool on our main box has an explicit class (read, write or high), and a hook refuses any write in a headless session unless that tool is on an allowlist. Before, 1 of our 114 write tools had a policy gate, and that one only logged. Now all 114 do, and replaying six months of real calls through it refuses none.

Article: https://workloft.ai/ships/headless-mcp-read-only-2026-12-20.html

## What we did

- Listed every MCP tool our Claude Code sessions can see, plus every MCP tool name in six months of agent traces: 229 tools across 18 servers.
- Classified each by verb, with hand overrides where the name misleads: 115 read, 94 write, 20 high (outward-facing or destructive: send, reply, publish, share, delete, clear). One reviewable policy file.
- Added a PreToolUse hook on every `mcp__` call. It decides whether the session is unattended by walking up the process tree to Claude Code and checking for print mode (`claude -p`), which is how every cron job starts.
- Headless: reads pass, writes and high calls are refused with a message saying how to allowlist the tool. An unclassified tool counts as a write.
- Interactive: everything passes, and every write is logged with the tool name and input key names only, never values.
- Rollback is one environment variable (`MCP_POLICY_MODE=off` or `log-only`) or one settings backup.

## What we measured

| Check | Before | After |
|---|---|---|
| MCP write tools with an explicit policy | 1 of 114 (log only) | 114 of 114 |
| Real calls refused, six-month replay (13,949 calls, 491 sessions) | n/a | 0 |
| Planted headless write calls refused | n/a | 119 of 119 |
| Read tools still allowed headless | n/a | 115 of 115 |
| Hook overhead per MCP call | n/a | 27 ms median, 53 ms p95 |

Live test in the cron session that built it: a harmless hindsight write was refused; a read through our Workato MCP went through.

## Why it was worth doing

Unattended jobs are where a write does the most damage, because nobody is watching. An agent reading a page or a digest at 3am can be told by that content to send, publish or delete something. In six months our scheduled jobs made exactly one MCP call, a read, so read-only costs them nothing and turns a class of mistakes from possible into refused and logged. It is also an audit trail we can show a buyer who asks what an agent may do on its own.

## What's still off

- Interactive sessions are logged, not gated. Approval on high-risk calls when a person is driving is the next slice.
- The classifier is verb-based, so a new tool with a misleading name needs a hand override.
- It covers one box. Agents calling APIs directly, not through MCP, are outside its reach.
- The seven-day count of refusals in live cron jobs starts now; we will report it next week.
