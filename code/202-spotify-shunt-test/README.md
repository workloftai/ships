# Shunt spike: does sending big-file reads to a cheap model pay off for us?

Card: eedd2fc4, "How Spotify Used Portal to Reduce Claude Code Tokens by 90%". Built 26 Dec 2026.

Spotify's Shunt plugin blocks full reads of files over 350 lines and hands them to a cheaper
reader model. They report one large file dropping from 33,684 to 5,737 Claude tokens. We tested
the idea on our own code before adopting it.

## Setup
- 12 real fleet Python files, 419 to 914 lines (median 663): Gary, Maggie, research crons, evals.
- Per file, the main model writes 4 exam questions with answers from the full file: 2 "nav"
  (behaviour, which function does what) and 2 "exact" (a literal constant, threshold or string).
- Three arms answer the same questions:
  - **A full**: main model reads the whole numbered file.
  - **B digest**: a Haiku 5.5 reader writes a 500-word digest with line numbers; the main model sees only that.
  - **C hybrid**: digest first, then the main model may pull up to 3 line ranges (150 lines max) before answering. This is the realistic Shunt design.
- Main model and judge: Sonnet 5.5. Two replicates, 24 file-runs, 96 questions per arm.
- `eval.py` (harness), `analyse.py`, per-file results in `results.tsv` (question text kept private: it quotes our internal code).

## Results

| Arm | Main-model input tokens / file | Correct | Nav | Exact |
|---|---|---|---|---|
| A full read | 13,937 | 96/96 | 48/48 | 48/48 |
| B digest only | 2,443 (-82%) | 63/96 | 21/48 | 42/48 |
| C digest + ranged reads | 6,307 (-55%) | 93/96 | 45/48 | 48/48 |

The C arm pulled 62 lines per file on average. The reader paid about 13.8k Haiku input tokens per file.

Cost per file at list prices, input side, with Opus 5.5 as the main model ($4/MTok) and Haiku 5.5 as reader ($0.10 in, $0.50 out):
A $0.056, C $0.028, B $0.013.

### What surprised us
- The digest got the *exact* literals mostly right (42/48). It failed on *behaviour* (21/48): what
  happens when, which branch runs. A summary flattens the control flow, and the control flow is the answer.
- The 90% headline matches our digest-only arm (-82%), but that arm got a third of the answers wrong.
  The version that keeps quality saves about 55%.

## Does the fleet need it? (demand side)
We scanned 7 days of Bob's transcripts (967 sessions): 60 Read results and 2,398 Bash results.
Only **5 outputs ran over 350 lines** (3 Reads, 2 Bash), about 3,200 lines in total.
Bob already reads in ranges (`sed -n`, `head`, `offset/limit`). At the hybrid saving that's
roughly 35k Opus tokens a week, about **$0.14 a week**. Each cold digest also adds about
**12 seconds** of latency to that read (warm cache: 50 ms).

## Verdict: not adopted
Measured: 13,937 -> 6,307 main-model tokens per big-file read (-55%), at 96 -> 93/96 accuracy,
+12 s cold latency. Worth it for a monorepo agent doing bulk reads. Not worth it for our fleet,
which barely does any. The hook ships as an opt-in tool, not installed:

- `shunt.py`: PreToolUse hook (matcher `Read`). `SHUNT_MODE=advisory` (default) only logs;
  `enforce` denies the full read and returns the digest plus an instruction to re-read ranges.
  Digests cached by content hash in `~/.cache/shunt/`. Any error lets the read through.
  Tested: advisory, ranged read, small file, cold enforce (deny, 4.1k-char digest), warm cache, garbage input.

## Caveats
- The main model wrote the questions from the full file, which favours arm A. The 100% there is a ceiling, not a fair score.
- Python files only, 419 to 914 lines. Spotify's case was a 162k-line Java monorepo with much bigger files.
- Sonnet 5.5 stood in for Opus as the main model to keep the eval cheap. Token counts transfer; accuracy may differ slightly.
