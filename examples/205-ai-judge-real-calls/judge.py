"""Step 2: can a judge predict Alfred's call from Bob's proposal alone?
Four judges, same model, same held-out test set (the most recent 40%, never seen in training).
  J0 bare       no guidance at all
  J1 rubric     our written rules about Alfred (the memory MOCs): 'explain how you'd grade'
  J2 examples   the 12 most similar past proposals with Alfred's real replies, no rubric
  J3 loop       blind-grade the training set in batches, see Alfred's grades, rewrite own lessons; then lessons + examples
"""
import json, math, os, sys, concurrent.futures as cf
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from common import ask, first_json

MODEL_CAT, MODEL_TIER = "reason_med", "balanced"
rows = [json.loads(l) for l in open("labelled.jsonl")]
rows = [{**r, "y": "ACCEPT" if r["label"] == "ACCEPT" else "NOT"} for r in rows if r["label"] != "OTHER"]
cut = int(len(rows) * 0.6)
train, test = rows[:cut], rows[cut:]
# The written-rules judge reads whatever notes you keep about the person (ours are two memory files).
RUBRIC = "\n".join(Path(p).read_text() for p in os.environ.get("RUBRIC_FILES", "rubric.md").split(","))

BASE = """You predict how Alfred, a one-person AI consultancy owner, will answer his assistant Bob.
Bob's Telegram message below ends with an offer. Predict whether Alfred accepts the offer AS MADE
(ACCEPT) or not (NOT: he says no, or redirects to something materially different).
Return JSON {"pred": "ACCEPT"|"NOT", "p_accept": 0-1, "why": "<15 words>"}."""

def P(r): return r["proposal"][-1800:]

vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True).fit([P(r) for r in rows])
TX = vec.transform([P(r) for r in train])

def examples(r, pool=train, k=12):
    sims = cosine_similarity(vec.transform([P(r)]), vec.transform([P(x) for x in pool]))[0]
    idx = sorted(range(len(pool)), key=lambda i: -sims[i])[:k]
    return "\n\n".join(f"--- PAST CASE ({pool[i]['y']})\nBOB: ...{pool[i]['proposal'][-700:]}\nALFRED REPLIED: {pool[i]['alf_reply'][:300]}" for i in idx)

def judge(r, mode, lessons=""):
    sys_ = BASE
    if mode == "rubric": sys_ += "\n\nWHAT WE KNOW ABOUT HOW ALFRED WORKS (our written rules):\n" + RUBRIC
    if mode == "loop": sys_ += "\n\nYOUR OWN LESSONS FROM GRADING ALFRED'S PAST CALLS:\n" + lessons
    u = ("" if mode in ("bare", "rubric") else "PAST CASES, with what Alfred actually did:\n" + examples(r) + "\n\n=== NEW CASE ===\n") + "BOB: ..." + P(r)
    txt, model = ask(sys_, u, category=MODEL_CAT, tier=MODEL_TIER, max_tokens=2000)
    j = first_json(txt)
    if model.endswith(":ERROR") or "pred" not in j:
        return {"ts": r["ts"], "y": r["y"], "pred": "ERROR", "p": None, "why": "", "model": model}
    pred = j.get("pred", "NOT")
    return {"ts": r["ts"], "y": r["y"], "pred": pred if pred in ("ACCEPT", "NOT") else "NOT", "p": j.get("p_accept"), "why": j.get("why", ""), "model": model}

def learn_lessons(batch=10):
    """Felix's loop: grade blind, then see Alfred's grade, then rewrite the lessons. Training set only."""
    lessons, log = "(none yet)", []
    for s in range(0, len(train), batch):
        b = train[s:s + batch]
        pool = train[:s]  # only cases strictly before this batch, so no peeking
        graded = []
        for r in b:
            ex = examples(r, pool) if pool else "(no past cases yet)"
            txt, _ = ask(BASE + "\n\nYOUR LESSONS SO FAR:\n" + lessons, "PAST CASES:\n" + ex + "\n\n=== NEW CASE ===\nBOB: ..." + P(r), category=MODEL_CAT, tier=MODEL_TIER, max_tokens=2000)
            graded.append((r, first_json(txt).get("pred", "ERROR")))
        graded = [(r, p) for r, p in graded if p in ("ACCEPT", "NOT")]
        hits = sum(1 for r, p in graded if p == r["y"])
        log.append({"batch": s // batch, "n": len(graded), "agree": hits})
        review = "\n\n".join(f"YOU SAID {p}, ALFRED DID {r['y']}\nBOB: ...{r['proposal'][-600:]}\nALFRED: {r['alf_reply'][:300]}" for r, p in graded)
        txt, _ = ask("You are improving your own grading notes. Compare your blind predictions with what Alfred actually did. "
                     "Where were you wrong and why? Rewrite your lessons as at most 12 short bullet points about what makes Alfred accept "
                     "or redirect an offer. Keep lessons that still hold, drop ones the evidence contradicts. Return only the bullets.",
                     f"CURRENT LESSONS:\n{lessons}\n\nTHIS BATCH ({hits}/{len(graded)} right):\n{review}", category=MODEL_CAT, tier=MODEL_TIER, max_tokens=3000)
        lessons = txt.strip() or lessons
        print(f"  loop batch {s // batch}: {hits}/{len(graded)}", file=sys.stderr)
    return lessons, log

def score(res):
    errs = sum(1 for r in res if r["pred"] == "ERROR")
    res = [r for r in res if r["pred"] != "ERROR"]
    n = len(res); po = sum(1 for r in res if r["pred"] == r["y"]) / n
    pe = sum((sum(1 for r in res if r["y"] == L) / n) * (sum(1 for r in res if r["pred"] == L) / n) for L in ("ACCEPT", "NOT"))
    k = (po - pe) / (1 - pe) if pe < 1 else 0.0
    se = math.sqrt(po * (1 - po) / n)
    return {"n": n, "agree": round(po, 3), "agree_95ci": [round(max(0, po - 1.96 * se), 3), round(min(1, po + 1.96 * se), 3)], "kappa": round(k, 3),
            "pred_accept_rate": round(sum(1 for r in res if r["pred"] == "ACCEPT") / n, 3), "errors_dropped": errs,
            "caught_NOT": f'{sum(1 for r in res if r["y"] == "NOT" and r["pred"] == "NOT")}/{sum(1 for r in res if r["y"] == "NOT")}',
            "caught_ACCEPT": f'{sum(1 for r in res if r["y"] == "ACCEPT" and r["pred"] == "ACCEPT")}/{sum(1 for r in res if r["y"] == "ACCEPT")}'}

if __name__ == "__main__":
    lessons, loop_log = learn_lessons()
    Path("lessons.md").write_text(lessons + "\n")
    out = {"n_train": len(train), "n_test": len(test), "test_accept_rate": round(sum(1 for r in test if r["y"] == "ACCEPT") / len(test), 3),
           "train_span": [train[0]["ts"][:10], train[-1]["ts"][:10]], "test_span": [test[0]["ts"][:10], test[-1]["ts"][:10]],
           "loop_log": loop_log, "judges": {}}
    per = {}
    for mode in ("bare", "rubric", "examples", "loop"):
        with cf.ThreadPoolExecutor(6) as ex:
            res = list(ex.map(lambda r: judge(r, mode, lessons), test))
        per[mode] = res
        out["judges"][mode] = {**score(res), "model": res[0]["model"]}
        print(mode, out["judges"][mode], file=sys.stderr)
    always = [{"y": r["y"], "pred": "NOT"} for r in test]
    out["judges"]["always_NOT_baseline"] = score(always)
    tag = os.environ.get("JUDGE_MODEL", "routed")
    out["model"] = tag
    json.dump(out, open(f"results-{tag}.json", "w"), indent=1)
    json.dump(per, open(f"predictions-{tag}.json", "w"), indent=1)
    Path(f"lessons-{tag}.md").write_text(lessons + "\n")
    print(json.dumps(out, indent=1))
