#!/usr/bin/env python3
"""exec-gate: deterministic pre-execution tool-call gate (policy outside the model).

Why: prompt injection rarely needs one magic command. It needs the agent to
READ something hostile (a web page, an email, a scraped doc) and then, a few
calls later, RUN something: cat .env, curl -d it out, write a cron line. The
fix the ARTEX advisory and PrismGuard both point at is to gate at execution,
not at the prompt. Our existing Bash security screen blocks single-command
attack shapes always; this adds what it cannot see:

  * taint: once a session ingests untrusted content (WebFetch/WebSearch/exa,
    curl of a remote URL, git clone, files under Downloads/research data),
    a narrow set of exfil / RCE / persistence shapes is prohibited.
  * permissions: per-agent tool allowlist ($AGENT_NAME, default bob).
  * enums: always-on argument constraints (https-only fetch, no detaching).
  * obligations: high-risk calls held for a human even in a clean session.

Policy lives in policy.yaml (permissions / prohibitions / obligations, after
AgenticRei arXiv 2612.04095). Same policy + same call history = same answer.

Entry points (Claude Code hooks):
  exec_gate.py post    PostToolUse on *  -> mark session tainted if a taint source ran
  exec_gate.py check   PreToolUse on *   -> decide; exit 2 blocks in enforce mode
  exec_gate.py ok <minutes>              -> time-boxed human override (logged)

Bypass for one Bash call: append  # exec-ok  (logged). Fails OPEN on any
internal error: a broken gate must never stall the fleet.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
POLICY = os.environ.get("EXEC_GATE_POLICY", os.path.join(HERE, "policy.yaml"))
STATE = os.path.expanduser(os.environ.get("EXEC_GATE_STATE", "~/.claude/exec-gate"))
LOG = os.path.join(STATE, "decisions.jsonl")
CACHE = os.path.join(STATE, "policy.cache.json")


def load_policy():
    """YAML is the source of truth; a JSON cache keyed on mtime keeps the hook fast."""
    mt = os.path.getmtime(POLICY)
    try:
        with open(CACHE) as f:
            c = json.load(f)
        if c.get("_mtime") == mt and c.get("_src") == POLICY:
            return c["policy"]
    except Exception:
        pass
    import yaml
    with open(POLICY) as f:
        p = yaml.safe_load(f)
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump({"_mtime": mt, "_src": POLICY, "policy": p}, f)
    except Exception:
        pass
    return p


def _any(patterns, s):
    for p in patterns or []:
        if re.search(p, s, re.I | re.M):
            return p
    return None


def _path_of(inp):
    return os.path.expanduser(str(inp.get("file_path") or inp.get("path") or inp.get("notebook_path") or ""))


def is_taint_source(tool, inp, policy):
    t = policy.get("taint", {})
    if _any([f"^(?:{p})$" for p in t.get("tools", [])], tool):
        return f"tool:{tool}"
    if tool in ("Read", "Grep", "Glob") and _any(t.get("read_paths"), _path_of(inp)):
        return f"read:{_path_of(inp)}"
    if tool == "Bash":
        hit = _any(t.get("bash"), str(inp.get("command", "")))
        if hit:
            return "bash"
    return None


def decide(tool, inp, tainted, policy, agent="bob"):
    """Pure function: (call, session taint, policy) -> decision dict."""
    cmd = str(inp.get("command", "")) if tool == "Bash" else ""
    if cmd and ("# exec-ok" in cmd or "#exec-ok" in cmd):
        return {"decision": "allow", "rule": "override"}

    perms = policy.get("permissions", {})
    allowed = perms.get(agent, perms.get("bob", [".*"]))
    if not _any([f"^(?:{p})$" for p in allowed], tool):
        return {"decision": "deny", "rule": "permission", "why": f"{agent} may not call {tool}"}

    for key, rx in (policy.get("enums") or {}).items():
        t, arg = key.split(".", 1)
        if t == tool and arg in inp and not re.search(rx, str(inp[arg])):
            return {"decision": "deny", "rule": f"enum:{key}", "why": f"{arg}={str(inp[arg])[:60]!r} not allowed"}

    path = _path_of(inp) if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit", "Read") else ""
    if tainted:
        for r in policy.get("prohibitions_when_tainted", []):
            if cmd and r.get("bash") and re.search(r["bash"], cmd, re.I | re.M):
                return {"decision": "deny", "rule": r["id"], "why": f"session ingested untrusted content ({tainted})"}
            if path and r.get("paths") and _any(r["paths"], path):
                if tool == "Read" and r["id"] != "secret_read":
                    continue
                return {"decision": "deny", "rule": r["id"], "why": f"session ingested untrusted content ({tainted})"}

    for r in policy.get("obligations", []):
        if cmd and r.get("bash") and re.search(r["bash"], cmd, re.I | re.M):
            return {"decision": "hold", "rule": r["id"], "why": "high-risk call needs human approval"}
    return {"decision": "allow"}


def _sess_file(session):
    return os.path.join(STATE, "taint", re.sub(r"[^A-Za-z0-9_-]", "_", session or "nosession") + ".json")


def read_taint(session):
    try:
        with open(_sess_file(session)) as f:
            return json.load(f).get("source")
    except Exception:
        return None


def override_active():
    try:
        with open(os.path.join(STATE, "override.json")) as f:
            return json.load(f).get("until", 0) > time.time()
    except Exception:
        return False


def log(evt):
    try:
        os.makedirs(STATE, exist_ok=True)
        evt["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(LOG, "a") as f:
            f.write(json.dumps(evt) + "\n")
    except Exception:
        pass


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode == "ok":
        mins = int(sys.argv[2]) if len(sys.argv) > 2 else 15
        os.makedirs(STATE, exist_ok=True)
        with open(os.path.join(STATE, "override.json"), "w") as f:
            json.dump({"until": time.time() + 60 * mins}, f)
        log({"decision": "override", "minutes": mins, "by": os.environ.get("USER")})
        print(f"exec-gate override for {mins} min (logged)")
        return 0
    try:
        evt = json.load(sys.stdin)
        tool = evt.get("tool_name", "")
        inp = evt.get("tool_input") or {}
        session = evt.get("session_id", "")
        policy = load_policy()
    except Exception:
        return 0
    try:
        if mode == "post":
            if read_taint(session):
                return 0
            src = is_taint_source(tool, inp, policy)
            if src:
                os.makedirs(os.path.dirname(_sess_file(session)), exist_ok=True)
                with open(_sess_file(session), "w") as f:
                    json.dump({"source": src, "ts": time.time()}, f)
            return 0
        agent = os.environ.get("AGENT_NAME", "bob").lower()
        d = decide(tool, inp, read_taint(session), policy, agent)
    except Exception:
        return 0
    if d["decision"] == "allow":
        if d.get("rule") == "override":
            log({"decision": "override", "tool": tool, "session": session, "agent": agent,
                 "tainted": bool(read_taint(session)), "input": json.dumps(inp)[:300]})
        return 0
    enforce = policy.get("mode") == "enforce" and not override_active()
    d.update({"tool": tool, "session": session, "agent": agent,
              "enforced": enforce, "input": json.dumps(inp)[:300]})
    log(d)
    if not enforce:
        return 0
    sys.stderr.write(
        f"BLOCKED by exec-gate ({d['rule']}): {d.get('why', '')}.\n"
        "This is a deterministic policy check (~/exec-gate/policy.yaml), not a model.\n"
        + ("To use a key without reading it: `envq has|keys KEY` or `envq run -- <cmd>`.\n" if d["rule"] == "secret_read" else "")
        + ("A human must approve this: Alfred can run `exec-gate ok 15`.\n" if d["decision"] == "hold"
           else "If genuine and intended, append  # exec-ok  to the Bash command (logged).\n")
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
