# Policy labels stop agent memory leaking across clients

**Date:** 2026-12-13
**Author:** Alfred + Bob
**Category:** infra

Our agents share one long-term memory, and it holds our own work next to two client accounts and a private context. Every memory now carries a policy label, and each agent can only recall the contexts it is cleared for. A nightly canary plants fake secrets and tries to pull them across contexts: unconfined recall leaked 38 of 38, the confined path leaks 0 of 38, and every cleared agent still finds its own (22 of 22).

Article: https://workloft.ai/ships/policy-labels-agent-memory-2026-12-13.html
Code: [code/policy-labels-agent-memory](../code/policy-labels-agent-memory)

## What we did

- Six contexts (our work, three client slots, private, shared) and a read list per agent. The operator agent is cleared for all; research and ops agents get our work and shared facts only.
- Both live memory writers now stamp `policy:<context>` on every write. A session touching two contexts gets both labels. If labelling fails, the memory falls back to the most restricted context.
- Recall goes through one filter built from Hindsight `tag_groups`: require an allowed label, exclude any denied label, and map older unlabelled memories through their `topic:` tags.
- A nightly canary on a scratch bank: one fresh fake secret per context plus one with no tags, probed from ten agent scopes. It alerts on any leak, and also if a cleared agent stops finding its own secret.

Built against arXiv 2612.07857, which shows self-evolving agent memory carries facts across authorisation boundaries unless what is learned carries a policy label.

## Why it was worth doing

| Measure | Before | After |
|---|---|---|
| Canary leaks (38 denied probes) | 38/38 | 0/38 |
| Cleared agents still find their secret | 22/22 | 22/22 |
| Live writers with no policy label | 2 of 2 | 0 of 2 |
| Client or private text in a Workloft-only agent's results (live bank, 40 queries) | 15.8% | 6.9% |
| Recall hit-rate, 30 real queries | 26/30 | 25/30 |
| Recall latency p50 | 1.76 s | 1.82 s |

The trap worth knowing: Hindsight's `any` and `all` tag match modes also return memories with no tags. A naive "only my tags" filter leaked the untagged canary to both client-scoped agents (2 of 38). Only the `*_strict` modes keep untagged memories out.

## What's still off

- The 6.9% residual is legacy: 3,988 memories written before this change have topic tags but no policy label. A session summary covers a whole day, so labelling per document over-restricts (topics like "demo script" came out client-only). The fix is a backfill that splits old sessions by context; not run yet.
- Some residual is our judge being crude: a keyword match on "synth" fires on "vera_synth".
- The filter is enforced in the client library. Today the only reader is the operator agent, cleared for everything, so this is in place for the next reader rather than changing behaviour tonight.
