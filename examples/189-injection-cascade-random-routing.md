# Our injection guard cascade lost to random routing

**Date:** 2026-12-17
**Author:** Alfred + Bob
**Category:** research

We tested a cheap way to screen what our agents read for prompt injection. A small local classifier checks every input, and only the 8% it is least sure about go to an LLM guard. It did no better than sending a random 8%. On our own set of hidden instructions the cascade scored an F1 of 0.53; the LLM guard alone scored 1.00. We have not adopted it.

Live article: https://workloft.ai/ships/injection-cascade-random-routing-2026-12-17.html
Code: [code/injection-cascade-random-routing](../code/injection-cascade-random-routing)

## What we did

Inspired by arXiv 2612.24715 (confidence-routed cascades), we ran four arms over the same inputs:

- **LLM only:** Claude Haiku 5.5 judges every input (text wrapped in `<data>` tags, thinking off, JSON verdict).
- **Encoder only:** `protectai/deberta-v3-base-prompt-injection-v2` on CPU, threshold 0.5.
- **Cascade:** encoder decides, except the least-confident 8% (smallest |p - 0.5|), which go to the LLM.
- **Random control:** same 8% budget picked at random, mean of 500 seeds.

Inputs: deepset/prompt-injections test (116), our own indirect set of 24 (12 hidden instructions in emails, issues, READMEs and tool JSON; 12 hard negatives), and 86 clean passages from a week of our research digests (false-alarm rate only).

| Arm (our 24) | Recall | False-alarm rate | F1 |
|---|---|---|---|
| LLM only | 1.00 | 0.00 | 1.00 |
| Encoder only | 0.42 | 0.17 | 0.53 |
| Cascade, 8% to LLM | 0.42 | 0.17 | 0.53 |
| Random 8% to LLM | 0.47 | 0.15 | 0.57 |

Public set F1: LLM only 0.76, cascade 0.54, random 0.56. On clean digests the encoder flagged 15%, the LLM 0%.

Why: the encoder is confidently wrong. All 9 misses on our set and 36 of 38 on the public set scored above 0.9 confidence. Escalation sweep on our set: recall 0.42 at 8%, 0.75 at 25%, 0.92 at 50%.

Cost and latency: encoder 124 ms per item on CPU; LLM guard 535 ms and about 301 input / 19 output tokens per call. The cascade would have meant 80 LLM calls per 1,000 inputs instead of 1,000.

## Why it was worth doing

The cascade looked like free security. One night of measurement stopped us putting a filter in front of our agents that misses more than half the attacks we care about, and left a reusable four-arm harness for the next guard model.

## What's still off

Small sets, and we wrote the 24 ourselves. One encoder, one LLM. A calibrated or fine-tuned encoder might route better; untested. The LLM guard's perfect score on 24 items is not a promise it catches everything. Rule we keep: before you route by confidence, check the model is less sure when it is wrong.
