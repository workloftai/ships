#!/usr/bin/env python3
"""Shunt spike: does routing big-file reads to a cheap reader model keep answer quality?

Arms (main agent = MAIN model, reader = READER model):
  A full     : main model reads the whole numbered file, answers 4 questions
  B digest   : reader writes a <=500-word digest; main model answers from digest only
  C hybrid   : digest first, main model may ask for up to 3 line ranges (<=150 lines total),
               then answers (the realistic Shunt design: block full reads, allow ranged ones)
Questions/keys are generated from the full file by MAIN; a separate judge call grades.
Metric: main-model input tokens per file, reader tokens, accuracy by question type.
"""
import json, os, re, sys, concurrent.futures as cf
import anthropic

MAIN = os.environ.get("MAIN", "claude-sonnet-5-5")
READER = os.environ.get("READER", "claude-haiku-5-5")
JUDGE = os.environ.get("JUDGE", "claude-sonnet-5-5")
FILES = [l.strip() for l in open(sys.argv[1]) if l.strip()]
OUT = sys.argv[2]
cli = anthropic.Anthropic()


def call(model, prompt, max_tokens=1500):
    for attempt in range(4):
        try:
            r = cli.messages.create(model=model, max_tokens=max_tokens + 4000,
                                    messages=[{"role": "user", "content": prompt}])
            return "".join(b.text for b in r.content if getattr(b, "type", "") == "text"), r.usage.input_tokens, r.usage.output_tokens
        except Exception as e:  # retry transient errors
            err = e
    raise err


def numbered(lines, a=1, b=None):
    b = b or len(lines)
    return "\n".join(f"{i:5d}  {lines[i-1]}" for i in range(max(1, a), min(b, len(lines)) + 1))


def js(text):
    m = re.search(r"\{.*\}|\[.*\]", text, re.S)
    return json.loads(m.group(0))


QGEN = """You are writing an exam about one source file. Read it and write exactly 4 questions
a developer working on this file would really need answered:
- 2 of type "nav": behaviour/navigation (which function does X, what happens when Y, what does Z call)
- 2 of type "exact": an exact literal from the code (a constant value, threshold, exact string, default arg)
Each answer must be short and checkable from the file. Return JSON only:
[{{"type":"nav|exact","q":"...","a":"...","line":N}}, ...]

FILE {path}:
{body}"""

DIGEST = """You are a bulk-reader worker. Another engineer agent will NOT see this file, only your digest.
Write a navigational digest (max 500 words): purpose; each top-level function/class with its line
range and one-line behaviour; key constants/config with their values; side effects (files, network,
env vars, DB). Cite line numbers.

FILE {path}:
{body}"""

ANSWER = """Answer these questions about {path}. Be brief, one line each. If you cannot tell, say "unknown".
Return JSON only: [{{"i":0,"answer":"..."}}, ...]

{ctx}

QUESTIONS:
{qs}"""

ASKRANGES = """You are an agent working on {path} ({n} lines). A hook blocked a full read and gave you this
digest instead. You may request up to 3 line ranges (150 lines total max) to answer the questions.
Return JSON only: {{"ranges":[[start,end], ...]}} (empty list if the digest suffices).

DIGEST:
{digest}

QUESTIONS:
{qs}"""

JUDGEP = """Grade each candidate answer against the key. Correct = same fact (wording may differ;
for exact-literal questions the literal must match). Return JSON only: [{{"i":0,"ok":true}}, ...]

{rows}"""


def run_file(path):
    lines = open(path, errors="ignore").read().splitlines()
    body = numbered(lines)
    qtxt, _, _ = call(MAIN, QGEN.format(path=path, body=body), 1200)
    qs = js(qtxt)[:4]
    qlist = "\n".join(f"{i}. {q['q']}" for i, q in enumerate(qs))
    res = {"path": path, "lines": len(lines), "qs": qs, "arms": {}}

    # reader digest (cheap model pays the full-file tokens)
    dg, r_in, r_out = call(READER, DIGEST.format(path=path, body=body), 1200)
    res["reader_tokens"] = {"in": r_in, "out": r_out}

    # A full
    t, i, o = call(MAIN, ANSWER.format(path=path, ctx="FILE:\n" + body, qs=qlist))
    res["arms"]["A_full"] = {"main_in": i, "main_out": o, "ans": js(t)}
    # B digest only
    t, i, o = call(MAIN, ANSWER.format(path=path, ctx="DIGEST (from a reader model):\n" + dg, qs=qlist))
    res["arms"]["B_digest"] = {"main_in": i, "main_out": o, "ans": js(t)}
    # C hybrid
    t1, i1, o1 = call(MAIN, ASKRANGES.format(path=path, n=len(lines), digest=dg, qs=qlist), 300)
    try:
        ranges = js(t1).get("ranges", [])[:3]
    except Exception:
        ranges = []
    budget, chunks = 150, []
    for a, b in ranges:
        a, b = int(a), int(b)
        b = min(b, a + budget - 1)
        if b < a or budget <= 0:
            continue
        chunks.append(numbered(lines, a, b)); budget -= (b - a + 1)
    ctx = "DIGEST:\n" + dg + ("\n\nREQUESTED LINES:\n" + "\n...\n".join(chunks) if chunks else "")
    t2, i2, o2 = call(MAIN, ANSWER.format(path=path, ctx=ctx, qs=qlist))
    res["arms"]["C_hybrid"] = {"main_in": i1 + i2, "main_out": o1 + o2, "ranges": ranges,
                               "lines_read": 150 - budget, "ans": js(t2)}

    # judge
    for arm, d in res["arms"].items():
        amap = {int(x.get("i", k)): x.get("answer", "") for k, x in enumerate(d["ans"])}
        rows = "\n".join(f"{k}. Q: {q['q']}\n   KEY: {q['a']}\n   CANDIDATE: {amap.get(k,'')}"
                         for k, q in enumerate(qs))
        g, _, _ = call(JUDGE, JUDGEP.format(rows=rows), 400)
        gm = {int(x["i"]): bool(x["ok"]) for x in js(g)}
        d["ok"] = [gm.get(k, False) for k in range(len(qs))]
    return res


if __name__ == "__main__":
    out = []
    with cf.ThreadPoolExecutor(6) as ex:
        futs = {ex.submit(run_file, p): p for p in FILES}
        for f in cf.as_completed(futs):
            try:
                out.append(f.result()); print("done", futs[f], flush=True)
            except Exception as e:
                print("FAIL", futs[f], repr(e)[:200], flush=True)
    json.dump(out, open(OUT, "w"), indent=1)
