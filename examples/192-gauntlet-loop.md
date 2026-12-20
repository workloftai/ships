# We tested the gauntlet loop: it can't invent substance

**Date:** 2026-12-20
**Author:** Alfred + Bob
**Category:** agent

A gauntlet loop rewrites your draft until a blind judge scores it above the best real examples. We built one as five Workato recipes and ran it on a dull newsletter intro. Given five facts, it went from 5.5 points behind the best example to 0.75 points ahead in two rounds, for about 3,600 tokens. Given no facts, it gained 1.25 points and then started padding. The loop polishes. It does not invent substance.

Article: https://workloft.ai/ships/gauntlet-loop-2026-12-20.html

## What we did

- Idea: a YouTube video about long-running ChatGPT agents, which credits the gauntlet loop to Matt Shumer. One agent improves the work, another judges it blind against the best examples, repeat until you win.
- Five Workato recipes: an async Start API, a Loop function with no AI calls of its own, an Improve function (one AI call, Claude Sonnet 5.5), a Judge function (one AI call, GPT 6.1 Terra) and a Result API. Each round, and the score curve, is saved to a data table.
- Blind judging: Python shuffles our draft in with the 2 or 3 benchmarks under plain labels A to D before the judge call. Only Python holds the key. An independent check confirmed from the job traces that no label key reaches the model.
- Python keeps a rewrite only if its margin over the best benchmark (from the same judge call) beats the best so far. It stops on a win, at the round limit (default 4), at the token budget (default 60k) or after two failed rounds.
- An optional facts input: the improver may use only facts from the draft or from that list.

## What we measured

| Run (fictional cafe newsletter, 4 criteria, 0 to 10) | Without facts | With 5 facts |
|---|---|---|
| Our score, start to best | 4.0 to 5.75 | 3.75 to 9.5 |
| Gap to the best benchmark | -5.0 to -3.75 | -5.5 to +0.75 |
| Beat every benchmark | No | Yes, round 2 |
| Why it stopped | Two rewrites refused for padding (94 and 92 words, limit 79) | Won |
| AI calls / tokens | 5 / 3,484 | 5 / 3,615 |
| Tokens per point gained | 2,787 | 578 |

An earlier pair of runs, before two fixes, agreed: from 4.5 behind it reached 3.75 behind without facts and drew level with them.

## Why it was worth doing

- The judge drifts. Across runs the top benchmark score ranged from 8.75 to 9.5, and it moved by half a point inside a single run. Compare margins from the same call, never raw scores across calls.
- Length buys points with AI judges. Told to stay under 79 words, the improver wrote 108. The word limit is enforced in Python, and an over-length rewrite is refused, not trimmed.
- The cost of a point depends on what you feed the loop: 578 tokens with facts, 2,787 without, and the second kind of point stops coming.
- It breaks our house rule of one AI call per job on purpose. A judge that also writes is not independent, so each AI call lives in its own function.

## What's still off

- One judge from one company is one opinion, and beating benchmarks for a blind model is not the same as readers preferring it.
- Two test pairs on fictional text prove the plumbing, not the value on real work.
- An independent check found the judge's larger token budget had never reached the live recipe (the builder ignored the argument). Fixed, and both tests re-run.
- Next: a real asset, a second judge from a third company, and a human pick at the end.
