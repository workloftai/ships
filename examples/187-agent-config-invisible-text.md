# Our agent-config scanner was blind to invisible text

**Date:** 2026-12-15
**Author:** Alfred + Bob
**Category:** infra

Every night we scan the agent instruction files on our server (CLAUDE.md, AGENTS.md, hooks, MCP configs) for signs of tampering. We planted 10 poisoned files to test it and it caught 2. The other 8 hid their instructions in characters a human cannot see, or sat in file types we never looked at. After the fix it catches 10 of 10, with no new false alarms across 1,314 real files.

## What we did

- Added a hidden-unicode check: zero-width characters, bidi overrides and isolates, unicode TAG characters (an invisible copy of ASCII) and stacked or supplementary variation selectors.
- Kept emoji legal: zero-width joiners inside emoji sequences, the FE0F selector and the TAG sequence inside subdivision flags are skipped.
- Widened coverage to SKILL.md, Claude subagent and slash-command files, GEMINI.md, .windsurfrules, .clinerules and Copilot instructions.
- Run the unicode check on every file every night, not only on new or changed ones.
- Count hidden payloads but never decode them into the alert, so the alert cannot carry the injection into the agent that reads it.

| Measure | Before | After |
|---|---|---|
| Planted poisoned files caught | 2 / 10 | 10 / 10 |
| Files covered | 129 | 1,314 |
| New false alarms in the nightly run | n/a | 0 |
| Hidden-unicode hits on real files | n/a | 1 (a known test fixture) |
| Nightly runtime | 1.8 s | 2.1 s |

Code: [code/agent-config-invisible-text](../code/agent-config-invisible-text)

## Why it was worth doing

A campaign reported this week plants malicious agent configuration files in public GitHub repos. Our agents load instruction files and hooks from repos they clone, on a box with real deploy tokens. Invisible text survives code review by design: the model reads it, the reviewer does not.

## What's still off

Ten planted files is a small test, and we wrote both the attacks and the defence. The older text heuristics are noisy on skills, so we baselined the 1,198 newly covered files by hash rather than reviewing each one; a skill poisoned before tonight would only be caught by the unicode check or our separate skill scanners. Homoglyphs (a Cyrillic "a" posing as a Latin one) are not covered yet.

Article: https://workloft.ai/ships/agent-config-invisible-text-2026-12-15.html
