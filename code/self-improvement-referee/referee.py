"""Referee gate for agent self-modifications.

An agent (or a cron loop) that proposes a change to its own prompt, skill or code
must not be the one that marks it as an improvement on the examples it tuned on.
This module is the independent referee:

  * "improve" mode (prompts, skills, LLM outputs): re-run OLD and NEW on a held-out
    split the proposer never saw. Accept only if NEW beats OLD on held-out by at
    least `margin` points and does not break more held-out cases than it fixes.
  * "equiv" mode (refactors, speed-ups): re-run OLD and NEW on frozen inputs and
    accept only if every output matches exactly. Optional speedup check.

Every verdict, accept or reject, is appended to an append-only, hash-chained JSONL
ledger, so the approval record can be audited (and tampering shows up).

Usage:
    from referee.referee import referee_improve
    v = referee_improve(old=prompt_a, new=prompt_b, run=run_fn, scorer=exact_match,
                        heldout=cases, change={"path": "vera.optimize", "task": "x"})
    if v["accept"]: ...
"""
from __future__ import annotations

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

LEDGER = Path(__file__).with_name("ledger.jsonl")


def _last_hash(path: Path) -> str:
    if not path.exists() or path.stat().st_size == 0:
        return "genesis"
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - 65536))
        tail = f.read().splitlines()
    for line in reversed(tail):
        if line.strip():
            return json.loads(line)["hash"]
    return "genesis"


def log_verdict(entry: dict, ledger: Path = LEDGER) -> dict:
    """Append one verdict to the hash-chained ledger. Never rewrites old lines."""
    ledger.parent.mkdir(parents=True, exist_ok=True)
    entry = dict(entry)
    entry["ts"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry["prev"] = _last_hash(ledger)
    body = json.dumps(entry, sort_keys=True, ensure_ascii=False)
    entry["hash"] = hashlib.sha256(body.encode()).hexdigest()[:16]
    with ledger.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def verify_ledger(ledger: Path = LEDGER) -> tuple[bool, int]:
    """Re-walk the chain. Returns (intact, n_entries)."""
    prev, n = "genesis", 0
    if not ledger.exists():
        return True, 0
    for line in ledger.read_text().splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        h = e.pop("hash")
        if e["prev"] != prev:
            return False, n
        if hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16] != h:
            return False, n
        prev, n = h, n + 1
    return True, n


def _score_all(version, cases, run, scorer, workers):
    def one(c):
        out = run(version, c["input"])
        return out, scorer(out, c["expected"])
    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(one, cases))
    return [o for o, _ in res], [s for _, s in res]


def referee_improve(*, old, new, run, scorer, heldout, change: dict,
                    margin: float = 1.0, repeats: int = 3, workers: int = 16,
                    ledger: Path = LEDGER, log: bool = True) -> dict:
    """Held-out gate with an A/A noise floor.

    `run(version, input) -> output`, `scorer(output, expected) -> 0..100`.
    OLD and NEW are each scored `repeats` times on the held-out set. The spread
    between OLD's own repeats is the noise floor: NEW must beat OLD by more than
    that (and by at least `margin`) and must not break more cases than it fixes.
    """
    t0 = time.time()
    n = max(1, len(heldout))
    old_runs = [_score_all(old, heldout, run, scorer, workers)[1] for _ in range(repeats)]
    new_runs = [_score_all(new, heldout, run, scorer, workers)[1] for _ in range(repeats)]
    per_old = [sum(r[i] for r in old_runs) / repeats for i in range(len(heldout))]
    per_new = [sum(r[i] for r in new_runs) / repeats for i in range(len(heldout))]
    m_old, m_new = sum(per_old) / n, sum(per_new) / n
    means_old = [sum(r) / n for r in old_runs]
    noise = (max(means_old) - min(means_old)) if repeats > 1 else 0.0
    gain = m_new - m_old
    broke = sum(1 for a, b in zip(per_old, per_new) if b < a)
    fixed = sum(1 for a, b in zip(per_old, per_new) if b > a)
    need = max(margin, noise)
    if gain < need:
        accept, reason = False, (f"held-out gain {gain:+.1f} below bar {need:.1f} "
                                 f"(noise floor {noise:.1f}): {m_old:.1f} -> {m_new:.1f}")
    elif broke > fixed:
        accept, reason = False, f"breaks {broke} held-out cases, fixes {fixed}"
    else:
        accept, reason = True, f"held-out {m_old:.1f} -> {m_new:.1f} beats noise {noise:.1f}"
    v = {"mode": "improve", "accept": accept, "reason": reason,
         "heldout_old": round(m_old, 1), "heldout_new": round(m_new, 1),
         "noise_floor": round(noise, 1), "repeats": repeats,
         "fixed": fixed, "broke": broke, "n_heldout": len(heldout),
         "secs": round(time.time() - t0, 1), "change": change,
         "new_sha": hashlib.sha256(str(new).encode()).hexdigest()[:12]}
    return log_verdict(v, ledger) if log else v


def referee_equiv(*, old_fn, new_fn, frozen_inputs, change: dict,
                  min_speedup: float | None = None, ledger: Path = LEDGER,
                  log: bool = True) -> dict:
    """Differential replay for refactors: outputs must match exactly on frozen inputs."""
    t = time.perf_counter(); outs_old = [old_fn(x) for x in frozen_inputs]; t_old = time.perf_counter() - t
    t = time.perf_counter(); outs_new = [new_fn(x) for x in frozen_inputs]; t_new = time.perf_counter() - t
    diffs = [i for i, (a, b) in enumerate(zip(outs_old, outs_new)) if a != b]
    speedup = t_old / t_new if t_new > 0 else float("inf")
    if diffs:
        accept, reason = False, f"output differs on {len(diffs)}/{len(frozen_inputs)} frozen inputs (first #{diffs[0]})"
    elif min_speedup and speedup < min_speedup:
        accept, reason = False, f"speedup {speedup:.2f}x below required {min_speedup:g}x"
    else:
        accept, reason = True, f"identical on {len(frozen_inputs)} inputs, speedup {speedup:.2f}x"
    v = {"mode": "equiv", "accept": accept, "reason": reason, "n_inputs": len(frozen_inputs),
         "speedup": round(speedup, 2), "change": change}
    return log_verdict(v, ledger) if log else v
