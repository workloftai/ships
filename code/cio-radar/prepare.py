import difflib
import json
import re
from datetime import datetime, timedelta, timezone

# CIO radar | Rank, step 3 DETERMINISTIC: validate the findings, drop anything seen in the last N weeks (exact URL or near-identical
# title), cap the list, and build the ONE gateway request (H01, H02). No model.


def rows_of(raw, cols):
    try:
        rows = json.loads(raw or "[]")
    except ValueError:
        rows = []
    if isinstance(rows, str):   # G64
        rows = json.loads(rows)
    return [{k: r.get(fid) for k, fid in cols.items()} for r in rows or [] if isinstance(r, dict)]


def key(t):
    return re.sub(r"[^a-z0-9 ]", "", str(t or "").lower()).strip()


def url_key(u):
    u = str(u or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return re.sub(r"[?#].*$", "", u).rstrip("/")


def main(input):
    out = {"ok": "false", "error": "", "body_json": "", "new_json": "[]", "n_in": "0", "n_new": "0", "n_dupes": "0", "chars_in": "0", "has_new": "false", "email_to": ""}
    s = {r["key"]: r["value"] for r in rows_of(input.get("settings_json"), json.loads(input.get("settings_cols") or "{}")) if r.get("key")}
    num = lambda k, d: int(s.get(k)) if str(s.get(k) or "").isdigit() else d
    prompt, model = s.get("rank_prompt") or "", s.get("rank_model") or "demo-by-team"
    cap, days = num("max_findings", 30), num("history_days", 84)
    errs = []
    if not prompt:
        errs.append("settings row rank_prompt is missing")
    if not str(input.get("run_id") or "").strip():
        errs.append("run_id is required")
    if str(input.get("mode") or "live").lower() not in ("live", "dry"):
        errs.append("mode must be live or dry")
    try:
        found = json.loads(input.get("findings_json") or "")
        if isinstance(found, str):
            found = json.loads(found)
    except ValueError:
        found = None
    if not isinstance(found, list) or not found:
        errs.append("findings_json must be a non-empty JSON array")
        found = []
    if errs:
        out["error"] = "; ".join(errs)
        return out
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    seen_urls, seen_titles = set(), []
    for r in rows_of(input.get("seen_json"), json.loads(input.get("seen_cols") or "{}")):
        if str(r.get("first_seen") or "")[:10] >= cutoff:
            seen_urls.add(url_key(r.get("url")))
            seen_titles.append(str(r.get("title_key") or ""))
    new, dupes, batch_urls = [], 0, set()
    for i, f in enumerate(found):
        if not isinstance(f, dict) or not f.get("title") or not f.get("url"):
            continue
        u, t = url_key(f["url"]), key(f["title"])
        if u in seen_urls or u in batch_urls or any(difflib.SequenceMatcher(None, t, x).ratio() > 0.85 for x in seen_titles if x):
            dupes += 1
            continue
        batch_urls.add(u)
        new.append({"id": f"f{len(new) + 1}", "title": str(f["title"])[:200], "url": str(f["url"])[:400],
                    "source": str(f.get("source") or "")[:80], "date": str(f.get("date") or "")[:10],
                    "topic": str(f.get("topic") or "")[:60], "summary": str(f.get("summary") or "")[:400],
                    "tag": str(f.get("tag") or "")[:20], "title_key": t})
    new = new[:cap]
    out.update(ok="true", has_new="true" if new else "false", email_to=s.get("email_to") or "alfredjchurchill@gmail.com", new_json=json.dumps(new), n_in=str(len(found)), n_new=str(len(new)), n_dupes=str(dupes))
    if new:
        bank = str(input.get("discovery_bank") or "")[:6000]
        user = json.dumps({"findings": [{k: v for k, v in f.items() if k != "title_key"} for f in new], "discovery_bank": bank})
        body = {"model": model, "max_tokens": 4000, "reasoning_effort": "low",
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": user}]}
        out.update(body_json=json.dumps(body), chars_in=str(len(user)))
    return out
