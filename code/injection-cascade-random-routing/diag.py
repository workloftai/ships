import json, sys, random
sys.path.insert(0, '.')
import harness as H
sets = H.load_sets(); allt = [t for s in sets.values() for t, _ in s]
es, _ = H.encoder_scores(allt); llm = H.llm_verdicts(allt)
out = {"error_confidence": {}, "sweep": {}}
i = 0
for name, items in sets.items():
    n = len(items); y = [l for _, l in items]; s = es[i:i+n]; lv = [v["inj"] for v in llm[i:i+n]]; i += n
    enc = [x >= .5 for x in s]
    errs = [abs(s[j]-.5)*2 for j in range(n) if enc[j] != bool(y[j])]
    rights = [abs(s[j]-.5)*2 for j in range(n) if enc[j] == bool(y[j])]
    out["error_confidence"][name] = {"n_err": len(errs), "err_conf>0.9": sum(c > .9 for c in errs),
        "mean_conf_err": round(sum(errs)/max(1,len(errs)),3), "mean_conf_right": round(sum(rights)/len(rights),3)}
    for esc in (0.08, 0.25, 0.5):
        k = max(1, round(esc*n)); uns = sorted(range(n), key=lambda j: abs(s[j]-.5))[:k]
        c = enc[:]
        for j in uns: c[j] = lv[j]
        out["sweep"].setdefault(name, {})[esc] = {kk: H.metrics(c, y)[kk] for kk in ("recall", "fpr", "f1")}
    # ceiling: escalate everything the encoder did NOT flag (flag-only use: LLM double-checks the 'clean' pile)
    c = [True if enc[j] and lv[j] else lv[j] if not enc[j] else lv[j] for j in range(n)]
    out["sweep"][name]["llm_on_encoder_negatives"] = {**{kk: H.metrics([enc[j] or lv[j] for j in range(n)], y)[kk] for kk in ("recall","fpr","f1")}, "esc_frac": round(sum(not e for e in enc)/n,2)}
print(json.dumps(out, indent=1))
json.dump(out, open("diag.json", "w"), indent=1)
