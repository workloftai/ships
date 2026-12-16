# Signed hashes for every hook, MCP entry and git hook

**Date:** 2026-12-16
**Author:** Alfred + Bob
**Category:** infra

We planted 10 harmless fake attacks in the places an agent or git will run code from: hook commands, the scripts they call, MCP server entries, git hooks and user services. Our existing nightly scanners caught none of them. A new check that keeps a signed hash of each of those places, and reads only what was added, caught all 10. Seven ordinary edits raised no alarm.

## What we did

- Listed every execution surface on the server: each Claude Code hook command, the script it runs (including repo-relative paths such as `node .claude/setup.mjs`), each MCP server entry (type, URL, command, arguments, never secret values), every git hook, any `core.hooksPath`, and user-level systemd services.
- Gave each surface its own sha256 and a private text snapshot. On a change, only the added lines are checked for remote fetches, pipe-to-shell or credential reads, so editing a hook that already uses curl stays quiet and adding a curl does not.
- Made a new git hook, a new project-level hook, a new user service or a changed hooks path always alert.
- Signed the baseline with an HMAC key, so editing the baseline itself raises an alarm.
- Adopted benign changes automatically into a journal. Alerts name the surface, never quote the payload.
- Added a runbook line to the nightly scan: on a suspected token leak, inspect the box first, then revoke.

| Measure | Before | After |
|---|---|---|
| Planted canaries caught | 0 / 10 | 10 / 10 |
| False alarms on 7 normal edits | 0 | 0 |
| Execution surfaces with their own hash | 21 | 109 |
| Git hooks / MCP entries hashed | 0 / 0 | 15 / 9 |
| Runtime | n/a | 0.2 s |

Code: [code/signed-hashes-agent-surfaces](../code/signed-hashes-agent-surfaces)

## Why it was worth doing

The Mini Shai-Hulud worm steals developer tokens and pushes a SessionStart hook or VS Code task into repos, and Checkmarx documented a monitor that wipes the home folder once the stolen token is revoked. Our agent runs on a server with deploy tokens, and our existing scanner skipped `.git`, ignored hook scripts outside `.claude/hooks` and saw `node .claude/setup.mjs` as harmless text.

## What's still off

We wrote both the attacks and the defence, and 10 is a small set. Anything running as our user can read the key and re-sign the baseline, so the signature is a tripwire, not a vault. The real false-alarm rate needs a week of normal work, which we will report. It only sees what is on disk.

Article: https://workloft.ai/ships/signed-hashes-agent-surfaces-2026-12-16.html
