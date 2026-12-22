import json


def main(input):
    """DETERMINISTIC: compare this week's harness measurements with the budget (harnesstax_rules) and with the last run at least
    min_gap_days old. ok = under budget and nothing grew back; otherwise grew_back / over_budget, with the components to look at.
    Also lists MCP servers still loaded although nothing called them in 30 days (candidates to switch off for Bob)."""
    snap = json.loads(input.get("snapshot_json") or "{}")
    rules = {"startup_budget": 18500, "growth_tokens": 300, "growth_pct": 0.25, "turn_avg_budget": 400, "min_gap_days": 5}
    cmap = json.loads(input.get("rules_cols_json") or "{}")
    for r in json.loads(input.get("rules_json") or "[]") or []:
        row = {cmap.get(k, k): v for k, v in (r or {}).items()}
        try:
            rules.update(json.loads(row.get("rules_json") or "{}"))
        except Exception:
            pass
    hmap = json.loads(input.get("runs_cols_json") or "{}")
    runs = sorted([{hmap.get(k, k): v for k, v in (r or {}).items()} for r in (json.loads(input.get("runs_json") or "[]") or [])],
                  key=lambda r: str(r.get("created_at") or ""))
    import datetime
    now = datetime.datetime.fromisoformat(str(snap.get("at") or datetime.datetime.now(datetime.timezone.utc).isoformat()))
    prev = None
    for r in reversed(runs):
        try:
            t = datetime.datetime.fromisoformat(str(r.get("created_at")).replace("Z", "+00:00"))
        except Exception:
            continue
        if (now - t).days >= int(rules["min_gap_days"]):
            try:
                prev = json.loads(r.get("components_json") or "{}")
            except Exception:
                prev = None
            break
    comps = snap.get("components") or {}
    total = int(snap.get("startup_total") or sum(int(v) for v in comps.values()))
    findings = []
    if total > int(rules["startup_budget"]):
        findings.append({"kind": "over_budget", "what": "startup context", "tokens": total, "budget": int(rules["startup_budget"])})
    if prev:
        for k, v in comps.items():
            p = int(prev.get(k) or 0)
            d = int(v) - p
            if d >= int(rules["growth_tokens"]) and (p == 0 or d / p >= float(rules["growth_pct"])):
                findings.append({"kind": "grew_back", "what": k, "tokens": int(v), "was": p})
    for k, t in (snap.get("turn") or {}).items():
        if int(t.get("avg") or 0) > int(rules["turn_avg_budget"]) and int(t.get("fires") or 0) >= 20:
            findings.append({"kind": "per_message", "what": k, "tokens": int(t["avg"]), "fires": int(t["fires"])})
    for s in snap.get("unused_servers") or []:
        findings.append({"kind": "unused_server", "what": s})
    kinds = {f["kind"] for f in findings}
    verdict = "over_budget" if "over_budget" in kinds else "grew_back" if "grew_back" in kinds else "trim" if kinds else "ok"
    summary = (f"Startup context {total:,} tokens (budget {int(rules['startup_budget']):,}). "
               + (f"{len(findings)} thing(s) to look at: " + "; ".join(
                   f"{f['what']} {f.get('was', '')}{'->' if 'was' in f else ''}{f.get('tokens', '')}".strip() for f in findings[:6])
                  if findings else "Nothing grew back.")
               + ("" if prev else " (first run, no previous week to compare.)"))
    return {"verdict": verdict, "summary": summary, "startup_total": str(total), "findings_json": json.dumps(findings),
            "components_json": json.dumps(comps), "previous_found": "yes" if prev else "no"}
