"""Re-judge recorded optimiser changes: single-pass referee vs noise-floor referee.

Truth = fresh 20-case set scored 3x per side (60 judgements per side), so the
"confirmed regression / improvement" label is not itself a coin flip.
Usage: python3 -m referee.rejudge replay_results_v3_24changes.json
"""
import json, sys
from pathlib import Path
from referee.replay import splits, run, evaluate, HERE
from referee.referee import referee_improve
from vera.optimize import exact_match

src = Path(sys.argv[1]); changes = json.loads(src.read_text())
out = []
for c in changes:
    tune, held, fresh = splits(c["task"], c["seed"])
    v = referee_improve(old=c["parent"], new=c["candidate"], run=run, scorer=exact_match,
                        heldout=held, change={"path": "vera.optimize", "task": c["task"],
                        "seed": c["seed"], "round": c["round"], "replay": "rejudge"},
                        ledger=HERE / "replay_ledger.jsonl")
    tr = {}
    if c["old_rule_keep"] or v["accept"]:
        fo = sum(evaluate(c["parent"], fresh)[0] for _ in range(3)) / 3
        fn = sum(evaluate(c["candidate"], fresh)[0] for _ in range(3)) / 3
        tr = {"truth_old": round(fo, 1), "truth_new": round(fn, 1)}
    r = {**c, "nf_keep": v["accept"], "nf_reason": v["reason"], "nf_noise": v["noise_floor"],
         "nf_held_old": v["heldout_old"], "nf_held_new": v["heldout_new"], **tr}
    out.append(r)
    print(f"{c['task']}/{c['seed']} r{c['round']} old_rule={c['old_rule_keep']} single={c['referee_keep']} "
          f"noisefloor={v['accept']} ({v['reason']}) {tr}", flush=True)
(HERE / "rejudge_results.json").write_text(json.dumps(out, indent=1))
