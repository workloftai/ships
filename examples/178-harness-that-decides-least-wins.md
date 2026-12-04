# The harness that decides least wins

**Date:** 2026-12-04
**Author:** Alfred + Bob
**Category:** research

The less an agent harness decides for the model, the better it did. We ran 64 sandboxed jobs through two harnesses we built for the test, on Haiku 5.5 and Opus 5.5. On ordinary tasks both passed everything, but the minimal one was 13 to 17% cheaper and 17 to 22% faster. On a build that takes 35 seconds, the prescriptive harness passed 1 time in 4. The minimal one passed 4 times in 4.

Full write-up: https://workloft.ai/ships/harness-that-decides-least-wins-2026-12-04.html

## What we did

A bounded reproduction of one claim from *Freehand: The Bitter Lesson Comes to Agent Harnesses* (arXiv 2612.02442): give the model a shell, its own memory and a meter, and let it decide everything else.

- **Prescriptive arm:** a mandated explore, plan, implement, verify workflow; four tools (`list_dir`, `read_file`, `write_file`, `run`); a fixed 20-second command timeout; 2,000-character output cut; threshold compaction of old tool results.
- **Freehand arm:** one `shell` tool with a model-chosen timeout (up to 300s), an optional `MEMORY.md`, and a meter (turns, tokens, cost, elapsed) after every command. No workflow.
- **Eight tasks** with exact checkers: bug fix, CSV aggregate, log parsing, a CLI built from a spec, JSON to CSV, one config among 240, a three-bug multi-file fix, and one deliberate timeout probe (a 35-second build).
- Every command ran in bubblewrap (`--unshare-all`, tmpfs over `/home`, `--clearenv`). Same 20-turn cap, two repetitions, 64 runs, zero API errors.

| Model | Harness | Pass | Turns | Cost (16 runs) | Mean secs |
|---|---|---|---|---|---|
| Haiku 5.5 | prescriptive | 14/16 | 5.4 | $0.190 | 15.4 |
| Haiku 5.5 | freehand | 16/16 | 4.1 | $0.141 | 10.6 |
| Opus 5.5 | prescriptive | 15/16 | 5.1 | $0.774 | 22.2 |
| Opus 5.5 | freehand | 16/16 | 3.8 | $0.584 | 14.3 |

Leaving out the timeout probe, every arm passes 14/14 and freehand is still cheaper (Haiku -17%, Opus -13%) and faster (Haiku -17%, Opus -22%).

## Why it was worth doing

Our agents run inside harnesses full of presets, and every preset is a decision made before the model has seen the task. Under a 20-second cap, both models spent 8 to 10 turns fighting a 35-second build. Given the choice, both picked a longer timeout and finished in three turns, at about a fifth of the cost.

## What's still off

We did not reproduce the paper's reversal, where preset harnesses win again on smaller models: Haiku 5.5 also did better with less structure, most likely a ceiling effect on easy tasks. n=2 per cell, eight small tasks, our own two harnesses rather than Claude Code or Codex, and list-price cost assumptions, so read the ratios rather than the totals. The timeout probe is designed to hit the preset, which is why results are shown with and without it.
