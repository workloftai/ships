#!/usr/bin/env python3
"""UserPromptSubmit hook: match the message against the playbook registry; inject the playbook (full text first time per
session, a one-line reminder after). SessionStart mode (--list): pin the list of playbooks. Never blocks; fails silent."""
import json, os, re, sys
H = os.path.expanduser("~/playbooks")
def out(ctx, event):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": ctx}}))
try:
    reg = json.load(open(f"{H}/registry.json"))
    if "--list" in sys.argv:
        lines = [f"- {p['name']}: ~/playbooks/cache/{p['slug']}.md (doc https://docs.google.com/document/d/{p['gdoc_id']}/edit)" for p in reg]
        out("<playbooks>\nPlaybook library (one Google Doc per playbook; the doc is the rule). When a task touches one, READ it before acting, "
            "and log new lessons back to the doc's Open improvements / Change log (dated). Missing playbook for a recurring topic? Offer to start one.\n"
            + "\n".join(lines) + "\n</playbooks>", "SessionStart"); sys.exit(0)
    data = json.load(sys.stdin)
    text = (data.get("prompt") or "").lower()
    sid = data.get("session_id", "x")
    hits = []
    for p in reg:
        score = sum(1 for k in p["keywords"] if re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", text))
        if score: hits.append((score, p))
    if not hits: sys.exit(0)
    hits.sort(key=lambda x: -x[0])
    seen_f = f"/tmp/playbook-seen-{re.sub(r'[^A-Za-z0-9-]', '', sid)}"
    seen = set(open(seen_f).read().split()) if os.path.exists(seen_f) else set()
    parts = []
    for _, p in hits[:2]:
        cache = f"{H}/cache/{p['slug']}.md"
        if p["slug"] not in seen and os.path.exists(cache):
            parts.append(f"📘 PLAYBOOK MATCH: {p['name']}. Follow it; it overrides habit. Full text (synced from the Google Doc):\n" + open(cache).read()[:8000])
            seen.add(p["slug"])
        else:
            parts.append(f"📘 Playbook in play: {p['name']} (~/playbooks/cache/{p['slug']}.md, already loaded this session). Follow it; log lessons back to the doc.")
    open(seen_f, "w").write(" ".join(seen))
    out("<playbook>\n" + "\n\n".join(parts) + "\n</playbook>", "UserPromptSubmit")
except Exception:
    sys.exit(0)
