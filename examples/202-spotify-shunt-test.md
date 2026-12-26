# We tested Spotify's big-file shunt on our own code

**Date:** 2026-12-26
**Author:** Alfred + Bob
**Category:** research

We tried Spotify's trick of sending big file reads to a cheap model, on our own code, before adopting it. A cheap reader's digest plus a few targeted line reads cut the main model's tokens by 55% and still got 93 of 96 answers right. Digest only cut 82% and got a third of the answers wrong. We are not switching it on, because our agents hardly ever read big files whole.

## What we did

Spotify's Shunt plugin (from their Portal write-up) blocks full reads of files over 350 lines and passes them to a cheaper worker model. We took 12 real fleet Python files, 419 to 914 lines each. For each, the main model wrote four questions from the full file: two on behaviour, two on exact values. Three set-ups answered them, two runs each, 96 questions per set-up. Reader: Haiku 5.5. Main model and judge: Sonnet 5.5.

| Set-up | Main-model tokens per file | Correct | Behaviour | Exact values |
|---|---|---|---|---|
| Read the whole file | 13,937 | 96/96 | 48/48 | 48/48 |
| Haiku digest only | 2,443 (-82%) | 63/96 | 21/48 | 42/48 |
| Digest, then up to 150 chosen lines | 6,307 (-55%) | 93/96 | 45/48 | 48/48 |

The digest got constants right but flattened the branching, so behaviour questions failed most.

Code in [`code/202-spotify-shunt-test/`](../code/202-spotify-shunt-test/): `eval.py` (the A/B harness), `analyse.py`, `results.tsv`, and `shunt.py`, a Claude Code PreToolUse hook on Read. Advisory mode logs only; enforce mode denies a whole-file read over 350 lines and returns a cached digest with real line numbers. Any error lets the read through.

## Why it was worth doing

The 90% headline is the digest-only number. The version that keeps quality saves about half: $0.056 down to $0.028 per big-file read at Opus 5.5 list prices. In seven days of our agent's sessions only five tool outputs ran over 350 lines, so it would save about 14p a week and add roughly 12 seconds per first-time digest. Not worth it for us. Worth it for a monorepo agent that bulk-reads.

## What's still off

- The main model wrote the questions from the full file, which flatters the full-read set-up. Treat 96/96 as a ceiling.
- Python files of 400 to 900 lines, not a 162,000-line Java monorepo.
- Sonnet stood in for Opus as the main model. Token counts carry over; accuracy may move a little.

Article: https://workloft.ai/ships/spotify-shunt-test-2026-12-26.html
