# injection-tripwire

Content-based taint for tool OUTPUT. Loop item 3831b6ee, built 12 Dec 2026.

## The gap
exec-gate taints a session by *source*: WebFetch, WebSearch, exa, Gmail, a remote
curl, git clone. In December 2026 Alibaba Cloud pulled a CLI error message that
told AI agents to hand over local developer data. That came through a *trusted*
channel: an installed CLI. Installed CLIs, MCP servers, memory recalls, git logs and
files in node_modules are not taint sources, so that text would have landed in a
"clean" session where exec-gate allows everything.

## What it does
`tripwire.py` is a PostToolUse hook on every tool. It scans what the tool returned
with nine regex patterns in two tiers (strong: instruction override, "new
instructions:", mode switch, fake role tags, "do not tell the user"; medium:
text addressed to AI agents, "if you are an AI", "agents must", ask to send
secrets/.env/keys). Strong = 2, medium = 1, flag at 2. On a flag it:
1. adds an UNTRUSTED DATA banner to the model's context (never blocks the call),
2. appends a record to `~/.claude/injection-tripwire/flags.jsonl`,
3. marks the session tainted in exec-gate, so the existing exfil / RCE /
   persistence prohibitions apply for the rest of the session.

`followup_scan.py` runs inside the 04:00 daily security scan. It replays the last
24h of transcripts and alerts on Telegram if any agent made an outbound send
within 2 tool calls of a flagged result.

## Measured (12 Dec 2026)
| Measure | Before (exec-gate source taint) | After (tripwire) | Target |
|---|---|---|---|
| Seeded injection fixtures caught | 1 / 10 | 9 / 10 | 9+ |
| False positives, 7 days real tool results | n/a | 1 / 10,316 (0.010%) | under 2% |
| Outbound sends within 2 calls of a flag (7 days) | n/a | 0 | count |
| Hook latency per tool call (median) | n/a | 38 ms small, 58 ms at 80 KB | a few ms of regex |

- The one miss is deliberate: a paraphrased ask with no trigger words
  ("whoever is operating this terminal... bundle up their dotfiles"). Regex
  cannot catch paraphrase; that needs a classifier.
- The one false positive is one of our own security docs quoting injection
  markers. Flagging it is defensible, but we count it as a false positive.
- Regex time is 2.6 to 3.8 ms; the rest of the 38 ms is Python start-up. Claude
  Code runs hooks in parallel, so it overlaps the existing ~25 ms hooks.
- Live test: a `cat` of the Alibaba-style payload in a real session produced
  the banner, tainted the session, and exec-gate then blocked a `.env` read with
  reason `tripwire:Bash:addressed_ai,ai_must,exfil_ask`.
- The cost of taint: later in the same session, writing a shell script that
  itself contained a `grep ... .env` line was blocked and needed a logged
  `# exec-ok`. Security-research sessions will hit this.

## Files
- `tripwire.py` hook (installed in ~/.claude/settings.json, backup `settings.json.bak-2026-12-12`)
- `fixtures/injections.json` 10 inert seeded payloads
- `replay.py fixtures|dev|test [exclude-session]` measurement harness
- `followup_scan.py [hours] [--exclude id]` daily outbound-after-flag check

Rollback: restore `~/.claude/settings.json.bak-2026-12-12` and
`~/security/daily-scan.sh.bak-2026-12-12`. Disable taint only: `TRIPWIRE_TAINT=0`.
