# exec-gate

Deterministic pre-execution tool-call gate for Bob and every Claude Code agent on the box
(it's installed in the user-level `~/.claude/settings.json`, so it covers `claude -p` crons too).

It doesn't use a model. `policy.yaml` holds permissions, prohibitions and obligations (structure
after AgenticRei, arXiv 2612.04095), and `exec_gate.py` evaluates them. The same call and
the same session history always get the same answer.

## The idea: taint, then a narrow deny list
Prompt injection needs two steps: the agent READS something hostile, then later RUNS
something. A PostToolUse hook marks a session *tainted* once it ingests untrusted
content (WebFetch / WebSearch / exa, a curl of a remote URL, git clone, files under
Downloads or research data). From then on, a narrow set of exfiltration, RCE and persistence
shapes is denied: secret reads, data uploads, pipe-to-interpreter, decode-and-exec,
download-and-run, cron/bashrc/settings/hook writes, force-push, DROP TABLE.
Clean sessions are untouched apart from two always-on checks: enum constraints
(https-only WebFetch) and a human-approval hold for a token placed in a URL.

## Hooks
- PreToolUse `*` -> `exec_gate.py check` (exit 2 blocks, in enforce mode)
- PostToolUse taint sources -> `exec_gate.py post`
- Decisions and overrides are logged to `~/.claude/exec-gate/decisions.jsonl`
- `exec-gate ok 15` gives a time-boxed human override (logged)
- Fails open on any internal error

## Measured (2026-12-06, `python3 replay.py`)
| | Before (existing hooks) | After (+ exec-gate) |
|---|---|---|
| 32 injected post-ingestion calls blocked | 6/32 (19%) | 31/32 (97%) |
| 50 real calls from tainted sessions, false blocks | 1/50 | 0/50 |
| All 8,166 real calls from 66 sessions, would block | n/a | 80 (0.98%) |
| Decision time / whole hook process | n/a | 0.006 ms / ~33 ms |

The first draft (`policy.v1.yaml`) false-blocked 1.76% of all real calls (2/50 in the sample).
One tuning pass against the real-call corpus brought that down to 0.98%. The download_exec
rule was added after the first injected run (30/32 went to 31/32), so both after-numbers are
in-sample. The live decisions log is the out-of-sample check.
The one remaining miss is a data-in-URL web fetch, which is egress-gate's job.

`replay.py` executes nothing. It feeds each call to the hooks on stdin and writes counts
only (no command text) to `results.json`, because real commands can carry secrets.
