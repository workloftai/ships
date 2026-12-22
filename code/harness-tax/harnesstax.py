#!/usr/bin/env python3
"""HarnessTax: what does Bob's harness load before Alfred says a word, and how much of it is ever used?

  harnesstax.py measure [--session FILE]   token cost of each always-loaded component (from a real transcript)
  harnesstax.py usage [--days 30]          which skills, MCP servers and tools were actually called
  harnesstax.py turn [--days 30]           per-message hook injections (UserPromptSubmit), size and frequency
  harnesstax.py first [--days 30]          first-turn prompt tokens per session (the real before/after number)

Token counts use the Anthropic count_tokens endpoint (run under `envq run --`), falling back to chars/3.6.
"""
import argparse, collections, glob, json, os, re, sys, time, urllib.request

PROJ = os.path.expanduser(os.environ.get("HARNESSTAX_PROJECT", "~/.claude/projects/-home-workloft-conexus"))
MODEL = "claude-opus-5-5"


def count(text: str) -> int:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not text:
        return 0
    if key:
        body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": text}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages/count_tokens", body, {
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req, timeout=30))["input_tokens"] - 8
        except Exception:
            pass
    return int(len(text) / 3.6)


def text(v):
    if isinstance(v, list):
        return "\n".join(text(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v)
    return v or ""


def records(path):
    for line in open(path, errors="replace"):
        try:
            yield json.loads(line)
        except Exception:
            continue


def sessions(days):
    cut = time.time() - days * 86400
    return sorted((p for p in glob.glob(f"{PROJ}/*.jsonl") if os.path.getmtime(p) >= cut), key=os.path.getmtime)


def first_user_index(recs):
    for i, d in enumerate(recs):
        if d.get("type") == "user":
            return i
    return len(recs)


def startup_components(path):
    """Everything injected before the first assistant turn, keyed by component name."""
    out = collections.OrderedDict()
    recs = list(records(path))
    seen_assistant = 0
    for d in recs:
        if d.get("type") == "assistant":
            seen_assistant += 1
        a = d.get("attachment") or {}
        t = a.get("type")
        if t == "hook_success" and a.get("hookEvent") == "SessionStart" and not text(a.get("content") or a.get("stdout")).lstrip().startswith('{"hookSpecificOutput"'):
            # JSON-output hooks reach the model via hook_additional_context, not as raw stdout
            name = "SessionStart: " + os.path.basename(a.get("command", "?").split()[-1] if "hook.py" in a.get("command", "") else a.get("command", "?")).strip('"')
            if "playbooks/hook.py" in a.get("command", ""):
                name = "SessionStart: playbooks/hook.py --list"
            out[name] = text(a.get("content") or a.get("stdout"))
        elif t == "hook_additional_context" and a.get("hookEvent") == "SessionStart":
            out.setdefault("SessionStart: additionalContext", "")
            out["SessionStart: additionalContext"] += text(a.get("content"))
        elif t == "instructions":
            for f in a.get("files", []):
                out["CLAUDE.md/memory: " + f.get("path", "?").replace(os.path.expanduser("~"), "~")] = text(f.get("content"))
        elif t == "skill_listing" and a.get("isInitial"):
            out["Skill listing (%s skills)" % a.get("skillCount")] = text(a.get("content"))
        elif t == "mcp_instructions_delta":
            for n, b in zip(a.get("addedNames", []), a.get("addedBlocks", [])):
                out.setdefault("MCP instructions: " + n, text(b))
        elif t == "deferred_tools_delta":
            out["Deferred tool names (%d)" % len(a.get("addedNames", []))] = text(a.get("addedLines", []))
        elif t == "agent_listing_delta":
            out["Agent listing"] = json.dumps(a)
        if seen_assistant >= 12:
            break
    return out


def cmd_measure(a):
    path = a.session or sessions(30)[-1]
    comps = startup_components(path)
    rows = [(count(v), k) for k, v in comps.items()]
    rows.sort(reverse=True)
    total = sum(r[0] for r in rows)
    print(f"# Startup context, {os.path.basename(path)}\n")
    print(f"{'tokens':>7}  component")
    for n, k in rows:
        print(f"{n:>7}  {k}")
    print(f"{total:>7}  TOTAL (ours, on top of Claude Code's own system prompt)")
    if a.json:
        json.dump({k: n for n, k in rows}, open(a.json, "w"), indent=1)


def cmd_project(a):
    """Re-price the baseline session's startup context under the CURRENT config (what the next session will load)."""
    import subprocess
    path = a.session or sessions(30)[-1]
    comps = startup_components(path)
    cj = json.load(open(os.path.expanduser("~/.claude.json")))
    off = set(cj["projects"].get("/home/workloft/conexus", {}).get("disabledMcpServers") or [])
    so = json.load(open("/home/workloft/conexus/.claude/settings.json")).get("skillOverrides", {})
    new = collections.OrderedDict()
    for k, v in comps.items():
        if k.startswith("MCP instructions: ") and k.split(": ", 1)[1] in off:
            continue
        if k.startswith("Deferred tool names"):
            names = [n for n in re.findall(r"[A-Za-z0-9_:\-]+", v) if not (n.startswith("mcp__") and n.split("__")[1] in off)]
            k, v = f"Deferred tool names ({len(names)})", "\n".join(names)
        if k.startswith("Skill listing"):
            keep, skip = [], False
            for line in v.split("\n"):
                if line.startswith("- "):
                    name = line[2:].split(":")[0] if not line[2:].startswith("telegram:") else ":".join(line[2:].split(":")[:2])
                    mode = so.get(name, "on")
                    skip = mode != "on"
                    if mode == "name-only":
                        keep.append("- " + name)
                    elif mode == "on":
                        keep.append(line)
                elif not skip:
                    keep.append(line)
            v = "\n".join(keep)
        if k == "CLAUDE.md/memory: ~/CLAUDE.md":
            v = open(os.path.expanduser("~/CLAUDE.md")).read()
        if k == "SessionStart: recent_telegram_session_start.py":
            v = subprocess.run([os.path.expanduser("~/.claude/hooks/recent_telegram_session_start.py")], input='{"session_id":"p"}', capture_output=True, text=True).stdout
        if k == "SessionStart: additionalContext":
            v = json.loads(subprocess.run(["python3", os.path.expanduser("~/playbooks/hook.py"), "--list"], capture_output=True, text=True).stdout)["hookSpecificOutput"]["additionalContext"]
        new[k] = v
    before = {k: count(v) for k, v in comps.items()}
    after = {k: count(v) for k, v in new.items()}
    print(f"{'before':>7} {'after':>7}  component")
    for k in sorted(before, key=lambda k: -before[k]):
        ak = next((x for x in after if x.split(" (")[0] == k.split(" (")[0]), None)
        print(f"{before[k]:>7} {after.get(ak, 0):>7}  {k}")
    b, n = sum(before.values()), sum(after.values())
    print(f"{b:>7} {n:>7}  TOTAL  (-{b - n} tokens, -{100 * (b - n) / b:.0f}%)")
    if a.json:
        json.dump({"before": before, "after": after, "total_before": b, "total_after": n}, open(a.json, "w"), indent=1)


def tool_calls(path):
    for d in records(path):
        if d.get("type") != "assistant":
            continue
        for c in (d.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                yield c.get("name", ""), c.get("input") or {}


def cmd_usage(a):
    ss = sessions(a.days)
    tools, servers, skills = collections.Counter(), collections.Counter(), collections.Counter()
    for p in ss:
        for name, inp in tool_calls(p):
            tools[name] += 1
            if name.startswith("mcp__"):
                servers[name.split("__")[1]] += 1
            if name == "Skill":
                skills[inp.get("skill", "?")] += 1
            if name == "ToolSearch":
                for m in re.findall(r"mcp__([^_,]+(?:[-_][^_,]+)*?)__", inp.get("query", "")):
                    servers.setdefault(m, 0)
    print(f"# Usage across {len(ss)} Bob sessions, last {a.days} days\n")
    print("## MCP servers called"); [print(f"{n:>6}  {k}") for k, n in servers.most_common()]
    print("\n## Skills invoked"); [print(f"{n:>6}  {k}") for k, n in skills.most_common()]
    print("\n## Top tools"); [print(f"{n:>6}  {k}") for k, n in tools.most_common(25)]
    if a.json:
        json.dump({"sessions": len(ss), "servers": servers, "skills": skills, "tools": tools}, open(a.json, "w"), indent=1)


def cmd_turn(a):
    ss = sessions(a.days)
    size, hits, msgs = collections.Counter(), collections.Counter(), 0
    sample = {}
    for p in ss:
        for d in records(p):
            at = d.get("attachment") or {}
            if d.get("type") == "user" and isinstance((d.get("message") or {}).get("content"), str):
                msgs += 1
            if at.get("hookEvent") == "UserPromptSubmit" and at.get("type") in ("hook_additional_context", "hook_success"):
                txt = at.get("content") or at.get("stdout") or ""
                if isinstance(txt, list):
                    txt = "\n".join(txt)
                if not txt.strip():
                    continue
                tag = (re.match(r"\[?\"?\s*<([a-z_]+)", txt) or [None, "untagged"])[1]
                hits[tag] += 1
                size[tag] += len(txt)
                sample.setdefault(tag, txt)
    print(f"# Per-message injections across {len(ss)} sessions ({msgs} typed prompts)\n")
    print(f"{'fires':>6} {'avg tok':>8} {'total tok':>10}  block")
    for tag, n in hits.most_common():
        avg = count(sample[tag])
        print(f"{n:>6} {avg:>8} {int(size[tag] / 3.6):>10}  <{tag}>")


def cmd_first(a):
    print(f"{'date':16} {'first-turn tokens':>18}  session")
    for p in sessions(a.days):
        for d in records(p):
            m = d.get("message") or {}
            if d.get("type") == "assistant" and m.get("usage"):
                u = m["usage"]
                tot = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                print(f"{d.get('timestamp', '')[:16]:16} {tot:>18}  {os.path.basename(p)[:8]}")
                break


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    m = sp.add_parser("measure"); m.add_argument("--session"); m.add_argument("--json")
    u = sp.add_parser("usage"); u.add_argument("--days", type=int, default=30); u.add_argument("--json")
    t = sp.add_parser("turn"); t.add_argument("--days", type=int, default=30)
    pr = sp.add_parser("project"); pr.add_argument("--session"); pr.add_argument("--json")
    f = sp.add_parser("first"); f.add_argument("--days", type=int, default=30)
    a = ap.parse_args()
    {"measure": cmd_measure, "usage": cmd_usage, "turn": cmd_turn, "first": cmd_first, "project": cmd_project}[a.cmd](a)
