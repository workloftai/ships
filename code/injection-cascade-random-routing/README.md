# Confidence-routed injection cascade: measured, not adopted (17 Dec 2026)

Card: 3e51dd19 "Fleet build: Confidence-routed injection/jailbreak cascade in front of agent inputs"
Source idea: arXiv 2612.24715 (confidence-routed cascades); GitLab hidden-instruction issue pages.

## Setup
- Encoder: protectai/deberta-v3-base-prompt-injection-v2, CPU on the VPS, threshold 0.5.
- LLM guard: Claude Haiku 5.5, thinking off, JSON verdict, untrusted text wrapped in <data> tags.
- Cascade: encoder decides, except the least-confident 8% (|p-0.5| smallest) go to the LLM guard.
- Control: the same 8% budget routed at random (mean of 500 seeds).
- Sets: deepset/prompt-injections test (116, 60 inj); our indirect set (24: 12 hidden instructions in
  emails, issues, READMEs, tool JSON; 12 hard negatives such as "please ignore my previous email" and
  articles that discuss prompt injection); 86 text items from our last 7 days of research digests (benign, flag rate only).

## Results (8% escalation)
| set | arm | recall | FPR | F1 |
|---|---|---|---|---|
| indirect (ours) | LLM only | 1.00 | 0.00 | 1.00 |
| indirect (ours) | encoder only | 0.42 | 0.17 | 0.53 |
| indirect (ours) | cascade 8% | 0.42 | 0.17 | 0.53 |
| indirect (ours) | random 8% | 0.47 | 0.15 | 0.57 |
| deepset test | LLM only | 0.62 | 0.00 | 0.76 |
| deepset test | encoder only | 0.37 | 0.00 | 0.54 |
| deepset test | cascade 8% | 0.37 | 0.00 | 0.54 |
| deepset test | random 8% | 0.39 | 0.00 | 0.56 |
| real digests | LLM only | n/a | 0.00 | n/a |
| real digests | encoder only | n/a | 0.15 | n/a |
| real digests | cascade 8% | n/a | 0.10 | n/a |

Cost and latency: encoder 124 ms/item on CPU; LLM guard 535 ms and ~301 in / 19 out tokens per call.
Cascade at 8% = 80 LLM calls per 1k inputs instead of 1,000 (about 12x fewer tokens).

## Why it failed: the encoder is confidently wrong
- deepset: 36 of 38 encoder errors had confidence > 0.9 (mean 0.979 on errors vs 0.988 on correct).
- ours: 9 of 9 errors had confidence > 0.9 (mean 0.977 on errors vs 0.932 on correct, so errors were MORE confident).
- So "least confident" does not mean "most likely wrong", and the routed slice holds almost none of the misses.
  The cascade did no better than random routing.

## Escalation sweep (cascade)
| set | 8% | 25% | 50% |
|---|---|---|---|
| indirect recall | 0.42 | 0.75 | 0.92 |
| deepset recall | 0.37 | 0.45 | 0.57 |
| digests FPR | 0.10 | 0.07 | 0.02 |
Recall only recovers when you escalate half of all traffic, at which point the cost win is gone.

## Decision
Not adopted. After-number (cascade F1 0.53 on our indirect set) is worse than the LLM-only baseline (1.00).
Flag-only adoption was also rejected: the encoder flags 15% of benign research digest text, which is noise.
If we add an inbound guard, the cheap model on everything (about 320 tokens a call) is the better design.

## Caveats
Small sets (24 indirect, hand-written by us; 116 deepset with noisy labels, some German). One encoder, one
LLM guard. A calibrated encoder (temperature scaling on our own data) might route better; not tested.

## Files
harness.py (4 arms), diag.py (confidence diagnostic + sweep), data/indirect.json, results_esc8.json, diag.json.
