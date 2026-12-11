import json
import re
from datetime import datetime, timezone

# CIO radar | Rank, step 5 DETERMINISTIC: parse the ranking, keep at most 5, keep only evidence ids that were really sent (no invented
# links), build the digest text and the rows to save. No model.


def words(t, n):
    w = " ".join(str(t or "").split()).split()
    return " ".join(w[:n]) + ("..." if len(w) > n else "")


def main(input):
    out = {"ok": "false", "error": "", "write": "false", "top5_json": "[]", "digest": "", "subject": "", "to_seen": [], "steps_json": "[]",
           "warning": "", "run_date": ""}
    new = json.loads(input.get("new_json") or "[]")
    by_id = {f["id"]: f for f in new}
    try:
        g = json.loads(input.get("gateway_body") or "{}")
        if isinstance(g, str):
            g = json.loads(g)   # G64
    except ValueError:
        g = {}
    u = (g or {}).get("usage") or {}
    pt, ct = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)
    try:
        content = g["choices"][0]["message"]["content"] or ""
    except Exception:
        content = ""
    m = re.search(r"\{.*\}", content, re.S)
    try:
        parsed = json.loads(m.group(0)) if m else None
    except ValueError:
        parsed = None
    top = parsed.get("top5") if isinstance(parsed, dict) else None
    if not isinstance(top, list) or not top:
        out["error"] = "ranking reply did not parse; nothing saved. Raw: " + content[:300]
        return out
    clean = []
    for t in top:
        if not isinstance(t, dict):
            continue
        ev = [by_id[i] for i in (t.get("evidence_ids") or []) if isinstance(i, str) and i in by_id][:3]
        if not ev or not t.get("challenge"):
            continue   # no real evidence, no item
        clean.append({"rank": len(clean) + 1, "challenge": words(t["challenge"], 14), "why_now": words(t.get("why_now"), 40),
                      "workato_angle": words(t.get("workato_angle"), 35), "discovery_question": words(t.get("discovery_question"), 30),
                      "evidence": [{"title": e["title"], "url": e["url"], "source": e["source"], "date": e["date"], "tag": e["tag"]} for e in ev]})
        if len(clean) == 5:
            break
    if not clean:
        out["error"] = "no ranked item had valid evidence ids; nothing saved"
        return out
    run_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"CIO radar, week of {run_date}: top {len(clean)} challenges", ""]
    for c in clean:
        lines += [f"{c['rank']}. {c['challenge']}", f"Why now: {c['why_now']}", f"Workato angle: {c['workato_angle']}",
                  f"Ask: \"{c['discovery_question']}\""] + [f"Source: {e['source']} ({e['date']}, {e['tag']}) {e['url']}" for e in c["evidence"]] + [""]
    lines.append(f"{input.get('n_new')} new items this week, {input.get('n_dupes')} already seen. Made by Workato (CIO radar) from Rhea's public research.")
    digest = "\n".join(lines)
    write = str(input.get("mode") or "live").lower() == "live"
    rid = str(input.get("run_id") or "")
    seen = [{"url": f["url"], "title_key": f.get("title_key", ""), "title": f["title"], "first_seen": run_date, "run_id": rid} for f in new]
    steps = [{"n": 1, "name": "Read settings and history", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0},
             {"n": 2, "name": "Validate, dedupe, build request", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
              "chars_in": int(input.get("chars_in") or 0), "chars_out": int(input.get("chars_in") or 0)},
             {"n": 3, "name": "Model Gateway: rank top 5", "role": "AI", "ai_prompt_tokens": pt, "ai_completion_tokens": ct},
             {"n": 4, "name": "Check evidence, build digest", "role": "WORKFLOW", "ai_prompt_tokens": 0, "ai_completion_tokens": 0,
              "chars_in": len(content), "chars_out": len(digest)}]
    if write:
        steps.append({"n": 5, "name": "Save run and history, email digest", "role": "ACTION", "ai_prompt_tokens": 0, "ai_completion_tokens": 0})
    out.update(ok="true", write="true" if write else "false", top5_json=json.dumps(clean), digest=digest,
               subject=f"CIO radar: {clean[0]['challenge']} (+{len(clean) - 1} more)", to_seen=seen if write else [],
               steps_json=json.dumps(steps), run_date=run_date,
               warning="" if len(clean) == 5 else f"only {len(clean)} items had valid evidence")
    return out
