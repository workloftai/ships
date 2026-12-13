#!/usr/bin/env python3
"""Policy-label confinement for Hindsight memories.

Every write carries exactly-scoped `policy:<ctx>` tags; every recall is filtered
to the contexts the calling agent is cleared for. Built 2026-12-13 against
arXiv 2612.07857 (self-evolving agent memory leaks policy-denied data across
authorisation contexts unless learned artefacts carry policy labels).

Key Hindsight facts this relies on (checked against the live OpenAPI):
  * recall `tags_match` 'any' and 'all' INCLUDE untagged memories. Only the
    *_strict modes exclude them, so every leaf here is any_strict.
  * `tag_groups` are AND-ed; leaves/and/or/not compose.
  * observations (consolidated facts) inherit the source items' tags, so the
    same filter confines them.

Legacy memories (written before 2026-12-13) carry no policy tag. They are
mapped at recall time from their `topic:` tags: client/private topics map to
that context, everything else is treated as `workloft`.
"""
from __future__ import annotations

import json
import re
import urllib.request

BASE = "http://localhost:8888"

POLICIES = ["workloft", "client-a", "client-b", "client-c", "private", "shared"]

# Which contexts each agent may read. Bob is Alfred's operator across all of
# them; the research/ops agents only ever need Workloft + shared facts.
AGENT_SCOPES = {
    "bob": set(POLICIES),
    "larry": {"workloft", "shared"},
    "walt": {"workloft", "shared"},
    "maggie": {"workloft", "shared"},
    "gary": {"workloft", "shared"},
    "ruby": {"workloft", "shared"},
    "otto": {"workloft", "shared"},
    "vera": {"workloft", "shared"},
    "client-b-bot": {"client-b", "shared"},
    "client-c-bot": {"client-c", "shared"},
}

# Content/topic classifier for NEW writes. A memory can belong to several
# contexts; it is then only visible to agents cleared for ALL of them.
_RULES = {
    # Replace with your own context keywords.
    "client-a": r"client a|acme",
    "client-b": r"client b|globex",
    "client-c": r"client c|initech",
    "private": r"holiday|doctor|personal",
}
_RX = {k: re.compile(v, re.I) for k, v in _RULES.items()}

# Legacy topic tags (exact strings in the live bank) -> context.
LEGACY_TOPICS = {
    # Exact topic: tags already in your bank that identify a context.
    "client-a": ["topic:client-a", "topic:acme"],
    "client-b": ["topic:client-b", "topic:globex"],
    "client-c": ["topic:client-c", "topic:initech"],
    "private": ["topic:personal"],
}


def classify(text: str, topics: list[str] | None = None) -> list[str]:
    hay = text + " " + " ".join(topics or [])
    hits = [p for p, rx in _RX.items() if rx.search(hay)]
    return hits or ["workloft"]


def policy_tags(text: str, topics: list[str] | None = None) -> list[str]:
    return [f"policy:{p}" for p in classify(text, topics)]


def _leaf(tags, match="any_strict"):
    return {"tags": list(tags), "match": match}


def recall_filter(agent: str) -> list[dict]:
    """tag_groups that confine recall to `agent`'s cleared contexts."""
    if agent not in AGENT_SCOPES:
        raise PermissionError(f"unknown agent {agent!r}: no policy scope, refusing recall")
    allowed = AGENT_SCOPES[agent]
    denied = [p for p in POLICIES if p not in allowed]
    if not denied:
        return []  # cleared for everything: no filter, zero recall cost
    all_policy = [f"policy:{p}" for p in POLICIES]
    denied_topics = [t for p in denied for t in LEGACY_TOPICS.get(p, [])]
    allowed_topics = [t for p in allowed for t in LEGACY_TOPICS.get(p, [])]
    groups = [{"not": _leaf([f"policy:{p}" for p in denied] + denied_topics)}]
    legacy = {"not": _leaf(all_policy)}  # no policy label at all
    if "workloft" in allowed:
        legacy_branch = legacy  # denied topics already excluded above
    elif allowed_topics:
        legacy_branch = {"and": [legacy, _leaf(allowed_topics)]}
    else:
        legacy_branch = None
    ors = [_leaf([f"policy:{p}" for p in allowed])]
    if legacy_branch:
        ors.append(legacy_branch)
    groups.append({"or": ors})
    return groups


def _post(path, body, timeout=60):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def recall(agent: str, bank: str, query: str, max_tokens: int = 2048,
           types=("world", "experience", "observation")) -> list[dict]:
    body = {"query": query, "max_tokens": max_tokens, "types": list(types)}
    g = recall_filter(agent)
    if g:
        body["tag_groups"] = g
    return _post(f"/v1/default/banks/{bank}/memories/recall", body).get("results", [])


def retain(bank: str, item: dict, async_: bool = True) -> dict:
    """Retain with a mandatory policy label (classified if the caller gave none)."""
    tags = list(item.get("tags") or [])
    if not any(t.startswith("policy:") for t in tags):
        topics = [t[6:] for t in tags if t.startswith("topic:")]
        tags += policy_tags(item.get("content", ""), topics)
    bad = [t for t in tags if t.startswith("policy:") and t[7:] not in POLICIES]
    if bad:
        raise ValueError(f"unknown policy tag(s) {bad}")
    item = {**item, "tags": tags}
    return _post(f"/v1/default/banks/{bank}/memories", {"items": [item], "async": async_}, timeout=180)


if __name__ == "__main__":
    import sys
    agent = sys.argv[1] if len(sys.argv) > 1 else "walt"
    print(json.dumps(recall_filter(agent), indent=1))
