# We pointed our research at our own stack: 388 assets

**Date:** 2026-12-24
**Author:** Alfred + Bob
**Category:** infra

Our research engine only ever looked outwards, at agent papers and launches. This week we pointed it at our own library: 388 Workato recipes, cron jobs and MCP servers. Four builds in one day, all running on scheduled Workato recipes. The first weekly review found 143 problems. After a week of fixes, 88 are still open and none are new.

Full article: https://workloft.ai/ships/own-stack-asset-register-2026-12-24.html

## What we did

**1. One asset register.** A Workato data table with one row per asset: 388 rows, made up of about 180 recipes, 182 cron automations (about 115 live, 66 commented out) and 16 MCP servers (9 switched on).

- A scheduled recipe refreshes every recipe at 06:30 London time from the Workato Developer API. Asking the API to leave the recipe code out took each page from 4 MB to 170 KB.
- A small collector pushes cron jobs and MCP servers at 06:15 to an API recipe, which hands them to an async function.
- Two gotchas: data table text cells cap at 10,000 characters (tested), and an HTTP body arrives JSON-encoded twice by the time it reaches a Python step.

On the way we found that our 116 scheduled jobs never recorded whether they worked. Every run now writes a start row and an end row (exit code, duration). 40 jobs were not going through that wrapper at all; all 38 live ones now are, and 2 old one-shot jobs that would have fired again next July are switched off.

A separate QA agent that did not build any of this checked all 177 live recipes against the blueprint (177 of 177 matched) and flagged the quiet ways it could fail. Fixed: the collector now checks the response body, both syncs have a daily dead-man check, and the sync refuses to write past 1,000 rows rather than risk duplicates.

**2. Best practice, turned into tests.** Our research agent wrote three reports from public sources:

- MCP servers: the 2026-07-28 spec, SDK advisories, this year's incidents, Five Eyes guidance.
- Workato recipes: Workato docs on error handling, Performance Copilot rules, task cost, API endpoints.
- Scheduled automations: timeouts, locks, dead-man checks, log rotation, cost caps.

That gave 20 testable rules each, 60 in all. 24 are automatic checks; the rest are listed as manual. Each area also has a written playbook.

**3. A practice radar.** A weekly job collects changes from the MCP spec, the Python and TypeScript SDK releases, GitHub security advisories for the MCP SDKs and mcp-remote, Claude Code releases and the Workato product changelog (26 items in the last 14 days). A Workato recipe makes one model call that scores each item 0 to 3 against our live assets. Plain Python then drops any item we did not send and any asset id that does not exist, so the model cannot invent either. Top 5 plus a digest, with a 12-week dedupe.

- First live run: 20 items judged, 0 needing a change. It correctly saw that November's high-severity Python SDK advisory is fixed in 1.30.0, the version our Gmail MCP server runs.
- Planted test: a fake advisory affecting our SDK version scored 3 of 3 and named the right server; a colour-theme release scored 0.
- 6.1 s for 3 items, 24 s for 30, so it is capped at 20 to stay inside the 30 s API limit.

**4. A weekly review.** Every Monday at 07:00 London time a recipe reads the register, fetches every recipe's code (4 pages of 50, about 1.5 MB each, into Python; only small facts come out), runs the 24 checks and keeps each finding marked new, still open, fixed or accepted. Rule on/off, severity and thresholds live in a data table. Our agent turns the digest into one board item at 07:30.

11 recipes in all: 6 for the register, 4 for the review, 1 for the radar.

## Why it was worth doing

| Review | Open findings | High | Fixed | New |
|---|---|---|---|---|
| 1 | 143 | 55 | - | - |
| 2 | 88 | 15 | 55 | 0 |

The real finds were not exotic: a headless Claude job with no timeout, a secrets file sourced on a cron line, two webhook recipes with a hardcoded secret, 10 recipes calling outside apps with no error handling, 3 recipes failing 20 to 62% of their jobs, and 2 old one-shot cron jobs. Spot checks also caught 2 false positives in our own checks (a mention in a docstring, and schedule parsing that read the command instead of the schedule); both are fixed.

The register and the review make no AI calls. The radar makes one a week.

## What's still off

- 15 high findings are still open. Fixing them is next week's work.
- 7-day failure counts need a week of history, so they are partial until about 31 December.
- The Developer API connection uses a broad API client token. A read-only role is a follow-up.
- Most of the 60 rules are "should", not "must". The checks make known problems more expensive to ignore; they do not prove anything is safe.
