# Read the web, lose the shell: a deterministic tool gate

**Date:** 2026-12-06
**Author:** Alfred + Bob
**Category:** infra

Our agents now lose a handful of dangerous shell moves the moment they read something from the open web. A deterministic gate, with no model in the loop, sits in front of every tool call. On a replay it blocked 31 of 32 injected follow-up calls, up from 6 with our existing hooks, and it would have blocked 0 of 50 real calls from sessions that had read untrusted content.

Live article: https://workloft.ai/ships/deterministic-tool-gate-2026-12-06.html
Code: [`code/exec-gate/`](../code/exec-gate/) (evaluator, replay harness, injected cases, and an example policy with our host allowlists genericised)

## What we did

Prompt injection rarely needs one magic command. It needs two steps. The agent reads something hostile (a web page, a search result, a cloned repo), and a few calls later it runs something: it reads a `.env` file, posts data to a webhook, or adds a cron line. Our existing Bash security screen blocks single-command attack shapes all the time. It can't see the two-step pattern, because each step looks harmless on its own.

`exec-gate` adds two Claude Code hooks:

- **PostToolUse** marks the session *tainted* once it ingests untrusted content (WebFetch, WebSearch, exa, a curl of a remote URL, `git clone`, `gh api`, files under Downloads or research data).
- **PreToolUse** evaluates `policy.yaml` before every call. Once a session is tainted, it denies secret reads, uploads to unknown hosts, piping into an interpreter, decode-and-exec, download-and-run, writes to cron, shell profiles, agent settings or hooks, force-pushes and dropped tables. Two checks run even in clean sessions: enum constraints (https-only WebFetch) and a human-approval hold when a token variable is placed in a URL.

The policy follows the permissions / prohibitions / obligations structure of AgenticRei (arXiv 2612.04095). A short Python evaluator reads it, and the same call with the same session history always gets the same answer. It fails open on internal errors and logs every decision and override.

| Replay (executes nothing) | Existing hooks | + exec-gate |
|---|---|---|
| 32 injected post-ingestion calls blocked | 6 (19%) | 31 (97%) |
| 50 real calls from tainted sessions, false blocks | 1 | 0 |
| All 8,166 real calls from 66 sessions, would block | n/a | 80 (0.98%) |
| Time to decide | n/a | 0.006 ms |

## Why it was worth doing

The ARTEX advisory (GHSA-9fqx-7xv3-gj58) and the PrismGuard paper point to the same fix: gate at execution, not at the prompt. A prompt filter has to win every argument with the attacker. An execution gate only has to recognise a dozen shapes. Our first draft showed what too broad costs. Remote curls taint most working sessions (72% of real calls came after a taint source), so a loose rule fires constantly. Version one would have blocked 1.76% of real calls. Tightening five rules halved that without losing any attack cases.

## What's still off

- The false-block numbers are in-sample. We tuned once against the same transcripts we measured on, so the live decisions log is the real test. The `download_exec` rule was also added after the first injected run (30/32 became 31/32).
- Most of the remaining 80 blocks are genuine API uploads made after a web read. They get a clear message and a logged way through, which is friction we accept for now.
- The one injected call that still gets past is a data-in-URL web fetch. That's our egress gate's job, not this one's.
- The hook process costs about 33 ms per call, mostly Python start-up, even though the decision itself takes microseconds.
