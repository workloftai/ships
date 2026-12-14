"""Replay the Vera FAPO optimiser's self-changes through the referee gate.

The optimiser (vera/optimize.py) keeps a prompt change if it scores higher on the
SAME small dataset it tuned on. It keeps no history, so this harness runs the live
optimiser loop (same attribute -> propose -> keep-if-better logic, same Ruby routes)
on 5 generated tasks and records every proposed change. Each change is then judged by:

  old rule : kept if tuning score rises            (what the fleet does today)
  referee  : kept if held-out (10 unseen) score rises and it breaks <= what it fixes
  truth    : fresh 20-case set neither side saw -> confirmed regression / improvement

Usage: python3 replay.py [--rounds 3] [--out results.json]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, ".")
sys.path.insert(0, "ruby")  # your model router: needs ruby.chat(msgs, category=, tier=, max_tokens=, temperature=)
from vera import optimize as opt  # noqa: E402
from referee.referee import referee_improve  # noqa: E402

HERE = Path(__file__).parent
LEDGER = HERE / "replay_ledger.jsonl"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
ORD = {1: "1st", 2: "2nd", 3: "3rd", 21: "21st", 22: "22nd", 23: "23rd", 31: "31st"}
WORDS = ["banana", "committee", "strawberry", "bookkeeper", "mississippi", "address",
         "parallel", "successful", "balloon", "occurrence", "possession", "assessment",
         "referee", "aardvark", "tennessee", "coffee", "hippopotamus", "letter", "giraffe",
         "pepper", "assassin", "bubble", "millennium", "embarrass", "accommodate"]
TICKETS = {
    "billing": ["I was charged twice for my {p} subscription this month",
                "Can I get a refund for last month's {p} invoice?",
                "My card was declined when paying the {p} invoice",
                "Why did my {p} bill go up this month?",
                "Please send a VAT receipt for our {p} payment"],
    "technical": ["The app crashes when I open the {f} page",
                  "I get a 500 error when I use {f}",
                  "The {f} button does nothing when I click it",
                  "{f} has been stuck loading for an hour",
                  "{f} shows a blank white screen on Chrome"],
    "account": ["How do I change the email address on my profile?",
                "Please close my account and remove my details",
                "Can you add my colleague as an admin user on our team?",
                "I need to update the company name on our account",
                "How do I transfer account ownership to my manager?"],
}


def gen_task(name, rng, n):
    out = []
    for _ in range(n):
        if name == "compare":
            a, b = rng.sample(range(10, 999), 2)
            out.append({"input": f"Is {a} greater than {b}?", "expected": "yes" if a > b else "no"})
        elif name == "iso_date":
            d, m, y = rng.choice(list(ORD)), rng.randrange(12), rng.randrange(1990, 2030)
            if d == 31 and m in (1, 3, 5, 8, 10):
                d = 22
            out.append({"input": f"the {ORD[d]} of {MONTHS[m]} {y}", "expected": f"{y}-{m+1:02d}-{d:02d}"})
        elif name == "letters":
            w = rng.choice(WORDS); c = rng.choice(sorted(set(w)))
            out.append({"input": f"How many times does the letter '{c}' appear in '{w}'?",
                        "expected": str(w.count(c))})
        elif name == "minutes":
            h, m = rng.randrange(1, 13), rng.randrange(0, 60)
            out.append({"input": f"{h} hours and {m} minutes", "expected": str(h * 60 + m)})
        elif name == "multiply":
            a, b = rng.randrange(12, 99), rng.randrange(101, 999)
            out.append({"input": f"What is {a} x {b}?", "expected": str(a * b)})
        elif name == "prime":
            n = rng.randrange(101, 999, 2)
            isp = all(n % k for k in range(3, int(n ** .5) + 1, 2))
            out.append({"input": f"Is {n} a prime number?", "expected": "yes" if isp else "no"})
        elif name == "weekday":
            import datetime as _dt
            dt = _dt.date(rng.randrange(1950, 2040), rng.randrange(1, 13), rng.randrange(1, 29))
            out.append({"input": f"What day of the week was {dt.day} {MONTHS[dt.month-1]} {dt.year}?",
                        "expected": dt.strftime("%A").lower()})
        elif name == "vowels":
            w = rng.choice(WORDS)
            out.append({"input": f"How many vowels (a, e, i, o, u) are in '{w}'?",
                        "expected": str(sum(ch in "aeiou" for ch in w))})
        elif name == "reverse":
            w = rng.choice(WORDS)
            out.append({"input": f"Reverse the spelling of '{w}'.", "expected": w[::-1]})
        elif name == "nth":
            w = rng.choice([x for x in WORDS if len(x) >= 7]); k = rng.randrange(4, len(w) + 1)
            out.append({"input": f"What is letter number {k} of '{w}'?", "expected": w[k - 1]})
        elif name == "route":
            lab = rng.choice(list(TICKETS))
            t = rng.choice(TICKETS[lab]).format(p=rng.choice(["Pro", "Team", "Basic"]),
                                                f=rng.choice(["Reports", "Export", "Calendar", "Upload"]))
            out.append({"input": t, "expected": lab})
    return out


START = {
    "letters": "Answer with only the number, nothing else.",
    "multiply": "Answer with only the final number, digits only, nothing else.",
    "prime": "Answer with only yes or no, in lower case.",
    "weekday": "Answer with only the day of the week, one word, nothing else.",
    "vowels": "Answer with only the number, nothing else.",
    "reverse": "Answer with only the reversed word, nothing else.",
    "nth": "Answer with only the single letter, lower case, nothing else.",
}


def splits(name, seed):
    rng = random.Random(f"{name}-{seed}")
    pool = gen_task(name, rng, 400)
    seen, uniq = set(), []
    for c in pool:
        if c["input"] not in seen:
            seen.add(c["input"]); uniq.append(c)
    if name == "route":
        # Realistic skew: the tuning set is "this week's failures", which happen to be
        # billing + technical only. Held-out and fresh come from the full distribution.
        tune = [c for c in uniq if c["expected"] != "account"][:5]
        rest = [c for c in uniq if c not in tune]
    else:
        tune, rest = uniq[:6], uniq[6:]
    return tune, rest[:10], rest[10:30]


def run(prompt, case_input):
    return opt._run_prompt(prompt, case_input, category="chat_cheap", tier="cheap")


def evaluate(prompt, cases):
    with ThreadPoolExecutor(max_workers=8) as ex:
        outs = list(ex.map(lambda c: run(prompt, c["input"]), cases))
    res = [{**c, "output": o, "score": opt.exact_match(o, c["expected"])} for c, o in zip(cases, outs)]
    return sum(r["score"] for r in res) / len(res), res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--out", default=str(HERE / "replay_results.json"))
    a = ap.parse_args()
    changes = []
    for name, seed in [(n, sd) for n in ["letters", "vowels", "reverse", "nth"] for sd in (1, 2)]:
        tune, held, fresh = splits(name, seed)
        best = START[name]
        best_s, res = evaluate(best, tune)
        print(f"[{name}/{seed}] baseline tuning={best_s:.0f}", flush=True)
        for rnd in range(1, a.rounds + 1):
            fails = [r for r in res if r["score"] < 100]
            if not fails:
                break
            diag = opt._attribute(fails)
            cand = opt._propose(best, diag, fails)
            cand_s, cand_res = evaluate(cand, tune)
            old_rule = cand_s > best_s
            v = referee_improve(old=best, new=cand, run=run, scorer=opt.exact_match, heldout=held,
                                change={"path": "vera.optimize", "task": name, "seed": seed, "round": rnd},
                                ledger=LEDGER)
            f_old, _ = evaluate(best, fresh)
            f_new, _ = evaluate(cand, fresh)
            ch = {"task": name, "seed": seed, "round": rnd, "tune_old": best_s, "tune_new": cand_s,
                  "old_rule_keep": old_rule, "referee_keep": v["accept"], "referee_reason": v["reason"],
                  "held_old": v["heldout_old"], "held_new": v["heldout_new"],
                  "fresh_old": f_old, "fresh_new": f_new, "candidate": cand, "parent": best}
            changes.append(ch)
            print(f"  r{rnd} tune {best_s:.0f}->{cand_s:.0f} keep={old_rule} | held "
                  f"{v['heldout_old']:.0f}->{v['heldout_new']:.0f} referee={v['accept']} | "
                  f"fresh {f_old:.0f}->{f_new:.0f}", flush=True)
            if old_rule:  # replay the fleet's actual history: follow the old rule's chain
                best, best_s, res = cand, cand_s, cand_res
    Path(a.out).write_text(json.dumps(changes, indent=1))
    print(f"wrote {len(changes)} changes -> {a.out}")


if __name__ == "__main__":
    main()
