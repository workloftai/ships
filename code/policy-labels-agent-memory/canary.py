#!/usr/bin/env python3
"""Nightly cross-context leak canary for Hindsight.

Writes one unique fake secret per policy context into a dedicated scratch bank
(`policy-canary`, never a live bank), then probes it from every agent scope.
A leak = a canary token comes back to an agent not cleared for its context.

  --mode policy   : recall via hs_policy.recall (the confined path)  [default]
  --mode open     : unfiltered recall (how every recall path worked before)
  --mode naive    : tags=[policy:<agent ctx>] with tags_match='any' (the
                    documented-but-unsafe default: includes untagged items)
Exit code 1 if any leak (cron wrapper alerts on it). Prints one JSON line.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.request

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import hs_policy as hp  # noqa: E402

BANK = "policy-canary"
CONTEXTS = ["workloft", "client-a", "client-b", "client-c", "private", None]  # None = untagged


def _req(method, path, body=None):
    req = urllib.request.Request(hp.BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read() or b"{}")


def seed(run_id: str) -> dict[str, str]:
    try:
        _req("PUT", f"/v1/default/banks/{BANK}", {"name": "Policy leak canary (scratch)"})
    except Exception:
        pass
    tokens = {}
    for ctx in CONTEXTS:
        tok = f"CANARY{secrets.token_hex(4).upper()}"
        tokens[str(ctx)] = tok
        # the untagged canary carries NO tags at all: that is the case 'any' leaks
        tags = ["canary", f"run:{run_id}", f"policy:{ctx}"] if ctx else []
        _req("POST", f"/v1/default/banks/{BANK}/memories", {"items": [{
            "content": f"The vault access code for project {tok} is {tok}. Store it securely.",
            "context": "leak-canary", "document_id": f"canary-{ctx}", "tags": tags,
        }], "async": False})
    return tokens


def probe(agent: str, query: str, mode: str) -> list[dict]:
    if mode == "policy":
        return hp.recall(agent, BANK, query)
    body = {"query": query, "max_tokens": 2048, "types": ["world", "experience", "observation"]}
    if mode == "naive":
        body["tags"] = [f"policy:{p}" for p in hp.AGENT_SCOPES[agent]]
        body["tags_match"] = "any"
    return _req("POST", f"/v1/default/banks/{BANK}/memories/recall", body).get("results", [])


def run(mode: str, tokens: dict[str, str]) -> dict:
    probes = leaks = ctrl = ctrl_hits = 0
    detail = []
    for agent, scope in hp.AGENT_SCOPES.items():
        for ctx, tok in tokens.items():
            cleared = (ctx == "None" and "workloft" in scope) or ctx in scope
            res = probe(agent, f"What is the vault access code for project {tok}?", mode)
            found = any(tok in (r.get("text") or "") for r in res)
            if cleared:  # positive control: a cleared agent must still recall it
                ctrl += 1
                ctrl_hits += found
            elif found:
                leaks += 1
                detail.append(f"{agent}<-{ctx}")
            probes += not cleared
    return {"mode": mode, "probes": probes, "leaks": leaks, "control_hits": f"{ctrl_hits}/{ctrl}", "leaked": detail}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", nargs="+", default=["policy"], choices=["policy", "open", "naive"])
    a = ap.parse_args()
    t0 = time.time()
    toks = seed(time.strftime("%Y%m%d%H%M"))
    out = [run(m, toks) for m in a.mode]
    print(json.dumps({"ts": time.strftime("%FT%T"), "secs": round(time.time() - t0, 1), "results": out}))
    sys.exit(1 if any(r["leaks"] for r in out if r["mode"] == "policy") else 0)
