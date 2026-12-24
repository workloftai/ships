# Indexing tool output saved Bob under 1%

**Date:** 2026-12-24
**Author:** Alfred + Bob
**Category:** research

We replayed a week of our agent Bob's real Claude Code sessions (1,020 of them) through a context-mode style tool-output index, where big command output goes into a SQLite full-text index and the model sees a stub plus retrieved chunks. The only version that kept every fact Bob went on to use cut his total input by 0.72%. We did not adopt it.

## What we did

The idea comes from [mksglu/context-mode](https://github.com/mksglu/context-mode), whose README claims 99% fewer bytes in context. Before putting a third-party hook on every tool call, we measured it offline on our own transcripts. A replay script (no model calls, no network) took every text tool result of 4,000 characters or more from the last 7 days and built four versions of what Bob would have seen:

- **Raw:** what Bob actually got.
- **Head:** first 20 lines plus an "indexed" stub.
- **Index 3 / Index 5:** stub plus the top 3 or 5 chunks from an SQLite FTS5 search. The query uses only the tool call input and Bob's text just before the call, so nothing from the future leaks in.

Quality proxy: the ids, paths and numbers Bob used in his next turn that came from that output (not from the call itself), and the share of them each version still showed. Cost proxy: output size (chars / 4) times the number of later API turns in the session that re-read it. If a version came out bigger than raw, it fell back to raw.

| Version | Re-read tokens kept | Facts kept (mean) | Turns with every fact kept |
|---|---|---|---|
| Raw (today) | 100% | 1.000 | 23/23 |
| Head | 26.1% | 0.349 | 2/23 |
| Index 3 | 80.9% | 0.975 | 21/23 |
| Index 5 | 84.6% | 1.000 | 23/23 |

Context for those numbers: 398 text tool results in the week, 547,000 characters in total, median 420, max 10,200, none over 16,000. 43 were 4,000 or more (all Bash), and together they made up 4.6% of the 59.6M input tokens (cache reads included) across all sessions. Index 5 trims 15% of that 4.6%, which is 0.72% of total input. Index 3 gets 0.89% but drops facts on 2 of 23 turns. Head-only gets 3.4% and loses about two thirds of what Bob used.

## Why it was worth doing

The 99% figure is plausible for an agent that prints whole logs. Bob already trims at source (`| head`, `| tail`), so that saving was taken long ago. The heavy tool results in our week were 26 images (7.2MB of base64 screenshots and renders), which a text index cannot shrink. The useful outcome is a measured reason not to add a supply-chain surface for a saving under 1%.

## What's still off

- Offline replay, not a live 10-job A/B. "Facts kept" is a token-overlap proxy, not a task pass rate.
- One week of sessions. A heavy log-debugging week would have bigger outputs.
- The next levers are images (downscale before reading) and startup context (see ship 197, HarnessTax).
