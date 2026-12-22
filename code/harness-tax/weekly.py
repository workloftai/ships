#!/usr/bin/env python3
"""HarnessTax weekly check (client for the Workato recipe [ALF] API | HarnessTax | Run), 22 Dec 2026.
  weekly.py run [--cron] [--dry]   measure the newest Bob session's startup context, the last 7 days of per-message hook
                                    blocks and 30 days of MCP use -> recipe verdict -> bob-alert fail/ok harnesstax
                                    (--cron: only Mondays 07:xx London; --dry: print the snapshot, no recipe call)
  weekly.py status                 the last verdict
Needs ANTHROPIC_API_KEY for exact counts (run under `envq run --`); falls back to chars/3.6."""
import collections, datetime, json, os, re, subprocess, sys, urllib.error, urllib.request
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import harnesstax as H

API = "https://apim.workato.com/<your-workspace>/harnesstax-v1"
KEY = os.path.expanduser("~/workato/harnesstax/.api_key")
LAST = os.path.join(HERE, "runs", "last.json")
BOB = "/home/workloft/conexus"


def snapshot():
    path = H.sessions(8)[-1]
    comps = {k: H.count(v) for k, v in H.startup_components(path).items()}
    # per-message blocks, last 7 days
    fires, sample = collections.Counter(), {}
    for p in H.sessions(7):
        for d in H.records(p):
            a = d.get("attachment") or {}
            if a.get("hookEvent") == "UserPromptSubmit" and a.get("type") in ("hook_additional_context", "hook_success"):
                t = H.text(a.get("content") or a.get("stdout"))
                m = re.match(r"\[?\"?\s*<([a-z_]+)", t or "")
                if m:
                    fires[m[1]] += 1
                    sample.setdefault(m[1], []).append(t)
    turn = {k: {"fires": n, "avg": int(sum(H.count(x) for x in sample[k][:5]) / min(5, len(sample[k])))} for k, n in fires.items()}
    # MCP servers loaded for Bob but never called in 30 days
    used = collections.Counter()
    for p in H.sessions(30):
        for name, _ in H.tool_calls(p):
            if name.startswith("mcp__"):
                used[name.split("__")[1]] += 1
    cj = json.load(open(os.path.expanduser("~/.claude.json")))
    proj = cj["projects"].get(BOB, {})
    loaded = (set(cj.get("mcpServers", {})) | set(proj.get("mcpServers", {}))) - set(proj.get("disabledMcpServers") or [])
    unused = sorted(s for s in loaded if not used.get(s) and not used.get(s.replace("-", "_")))
    return {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "session": os.path.basename(path)[:8],
            "startup_total": sum(comps.values()), "components": comps, "turn": turn, "unused_servers": unused}


def post(body):
    req = urllib.request.Request(f"{API}/run", data=json.dumps(body).encode(), method="POST",
                                 headers={"API-TOKEN": open(KEY).read().strip(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {"status": "error", "message": e.read().decode()[:400]}


def run(dry=False):
    snap = snapshot()
    if dry:
        print(json.dumps(snap, indent=1)); return
    s, r = post({"snapshot_json": json.dumps(snap)})
    if s != 200 or r.get("status") != "done":
        raise RuntimeError(f"recipe failed: {s} {str(r)[:300]}")
    os.makedirs(os.path.dirname(LAST), exist_ok=True)
    json.dump({"at": snap["at"], "run_id": r.get("run_id"), "verdict": r["verdict"], "summary": r["summary"],
               "findings": json.loads(r.get("findings_json") or "[]"), "snapshot": snap}, open(LAST, "w"), indent=1)
    print(r["verdict"], "|", r["summary"])
    if r["verdict"] in ("over_budget", "grew_back"):
        subprocess.run(["bob-alert", "fail", "harnesstax", "HarnessTax: " + r["summary"][:400]], capture_output=True,
                       env=dict(os.environ, BOB_ALERT_NO_FYI="1"))
    else:
        subprocess.run(["bob-alert", "ok", "harnesstax"], capture_output=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["run"]:
        now = datetime.datetime.now(ZoneInfo("Europe/London"))
        if "--cron" in a and not (now.weekday() == 0 and now.hour == 7):
            sys.exit(0)
        try:
            run(dry="--dry" in a)
        except Exception as e:
            if "--cron" in a:
                subprocess.run(["bob-alert", "fail", "harnesstax-check", f"HarnessTax weekly check failed: {str(e)[:300]}"], capture_output=True)
            raise
    elif a[:1] == ["status"]:
        print(open(LAST).read() if os.path.exists(LAST) else "no run yet")
    else:
        print(__doc__); sys.exit(1)
