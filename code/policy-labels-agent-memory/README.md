# Policy labels for agent memory (Hindsight)

Two files, standard library only, against a Hindsight server (`BASE` in `hs_policy.py`).

- `hs_policy.py`: contexts, per-agent read scopes, a keyword classifier that labels every write
  (multi-label: a memory touching two contexts is only readable by agents cleared for both), and
  `recall_filter(agent)`, which builds Hindsight `tag_groups` that require an allowed `policy:` label,
  exclude any denied one, and map older unlabelled memories through their `topic:` tags.
- `canary.py`: seeds one fake secret per context (plus one with no tags) into a scratch bank and probes
  from every agent scope. `--mode open naive policy` compares unfiltered recall, a naive `tags_match=any`
  filter and the policy filter. Exit 1 on any policy-mode leak. Reports a positive control too.

Gotcha: in Hindsight, `tags_match` `any` and `all` also return memories with NO tags. Use the `*_strict`
modes (every leaf here is `any_strict`).

Our numbers (13 Dec 2026): open 38/38 leaks, naive 2/38, policy 0/38, positive control 22/22.
Edit `_RULES`, `LEGACY_TOPICS` and `AGENT_SCOPES` for your own contexts.
