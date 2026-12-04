# Freehand spike: does the harness that decides least win?

Bounded reproduction of one claim from *Freehand: The Bitter Lesson Comes to Agent
Harnesses* (arXiv 2612.02442): give a model a shell, its own memory and a meter, and let it
decide everything else, and it beats a harness that prescribes the workflow, tools, timeouts
and compaction. The paper also says the preset harness wins again on lower-tier models.

## Setup (4 Dec 2026)
- 8 seeded, oracle-checked shell tasks (`tasks.py`): bug fix, CSV aggregation, log parsing,
  build a CLI to spec, JSON to CSV, find a config needle, a three-bug multi-file fix, and one
  **timeout probe** (a build script that takes 35s).
- Two harnesses (`harness.py`), same 20-turn cap, same sandbox (bubblewrap: no network, no
  `$HOME`, empty env):
  - **prescriptive**: mandated EXPLORE, PLAN, IMPLEMENT, VERIFY; 4 tools; fixed 20s command
    timeout; 2,000-char output cut; threshold compaction.
  - **freehand**: one `shell` tool, model-chosen timeout (up to 300s), 8,000-char cut, optional
    MEMORY.md, a meter (turns, tokens, $, elapsed) after every command. No workflow.
- Models: `claude-haiku-5-5`, `claude-opus-5-5`. 2 repetitions. 64 runs, 0 API errors.

## Results

All 8 tasks:

| model | arm | pass | turns | cost $ (16 runs) | mean secs |
|---|---|---|---|---|---|
| Haiku 5.5 | prescriptive | 14/16 | 5.4 | 0.190 | 15.4 |
| Haiku 5.5 | freehand | 16/16 | 4.1 | 0.141 | 10.6 |
| Opus 5.5 | prescriptive | 15/16 | 5.1 | 0.774 | 22.2 |
| Opus 5.5 | freehand | 16/16 | 3.8 | 0.584 | 14.3 |

Excluding the timeout probe, every arm passes 14/14. Freehand is still cheaper (Haiku -17%,
Opus -13%) and faster (Haiku -17%, Opus -22%) with fewer turns.

On the timeout probe, prescriptive passed 1 of 4 (Opus got there once, after 10 turns and 97s).
Freehand passed 4 of 4 in 3 turns, at about a fifth of the cost.

## What we did not reproduce
The paper's lower-tier reversal. At Haiku 5.5 on these tasks, freehand still won. Likely a
ceiling effect: the tasks are easy enough that the crutch is never needed.

## Caveats
n=2 per cell; 8 small tasks; our own two harnesses, not Claude Code / Codex; costs use list-price
assumptions ($1/$5 Haiku, $5/$25 Opus per M tokens), so read the ratios rather than the dollars.
The timeout probe is deliberately designed to hit the preset; we report results with and without it.

## Run it
`ANTHROPIC_API_KEY=... python3 harness.py claude-haiku-5-5,claude-opus-5-5` (about 2 minutes).
Raw per-run records: `rep1-*.json`, `rep2-both.json`; table: `summary.txt`.
