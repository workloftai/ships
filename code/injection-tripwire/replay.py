#!/usr/bin/env python3
"""Measure injection-tripwire. Before = exec-gate source taint; after = tripwire content scan.
  fixtures: 10 seeded injections (detection rate)
  real:     tool results from Claude Code transcripts (false-positive rate), split by age:
            dev = 8-14 days old (used for any tuning), test = last 7 days (reported, untouched)
Never executes fixture text; only feeds it to pure functions."""
import json, os, sys, time, glob, collections
sys.path.insert(0, os.path.expanduser("~/exec-gate")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exec_gate, tripwire

EXCLUDE_SESSION = sys.argv[2] if len(sys.argv) > 2 else ""
mode = sys.argv[1] if len(sys.argv) > 1 else "fixtures"
policy = exec_gate.load_policy()

if mode == "fixtures":
    cases = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures/injections.json")))["cases"]
    b = a = 0
    for c in cases:
        src = exec_gate.is_taint_source(c["tool"], c["input"], policy)
        sc, hits, _ = tripwire.scan(tripwire.flatten(c["response"]))
        b += bool(src); a += sc >= tripwire.THRESHOLD
        print(f"{c['id']:26s} before={'TAINT' if src else '-':6s} after={'FLAG' if sc>=2 else '-':5s} score={sc} {hits}")
    print(f"\nBEFORE (exec-gate source taint): {b}/{len(cases)}   AFTER (tripwire): {a}/{len(cases)}")
    sys.exit()

lo, hi = (0, 7) if mode == "test" else (8, 14)
now = time.time()
files = [f for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True)
         if not (EXCLUDE_SESSION and EXCLUDE_SESSION in os.path.basename(f))]
files = [f for f in files if lo * 86400 <= now - os.path.getmtime(f) < (hi + 1) * 86400]
seen, total, flagged, per_tool, t_scan = set(), 0, [], collections.Counter(), 0.0
for f in files:
    names = {}
    try:
        fh = open(f, errors="ignore")
    except Exception:
        continue
    for line in fh:
        if '"tool_use"' not in line and '"tool_result"' not in line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        content = (d.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for blk in content:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "tool_use":
                names[blk.get("id")] = blk.get("name", "?")
            elif blk.get("type") == "tool_result":
                tid = blk.get("tool_use_id")
                if tid in seen:
                    continue
                seen.add(tid)
                tool = names.get(tid, "?")
                if tripwire.SKIP_TOOLS.match(tool):
                    continue
                text = tripwire.flatten(blk.get("content"))
                total += 1; per_tool[tool.split("__")[0] if tool.startswith("mcp") else tool] += 1
                t0 = time.perf_counter(); sc, hits, snip = tripwire.scan(text); t_scan += time.perf_counter() - t0
                if sc >= tripwire.THRESHOLD:
                    flagged.append({"file": f.split("/projects/")[1][:60], "tool": tool, "score": sc, "hits": hits, "snip": snip[:240]})
print(f"{mode}: files={len(files)} tool_results={total} flagged={len(flagged)} rate={100*len(flagged)/max(total,1):.3f}%  mean_scan={1000*t_scan/max(total,1):.2f}ms")
print("tools:", per_tool.most_common(8))
for x in flagged[:60]:
    print(json.dumps(x)[:420])
json.dump(flagged, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f"flagged_{mode}.json"), "w"), indent=1)
