#!/usr/bin/env python3
"""Daily: did any agent send something OUT within 2 tool calls of a tool result
that looked like an injection? Replays Claude Code transcripts (default last 24h),
re-scans every tool result with tripwire.scan, and checks the next 2 tool calls in
the same transcript for outbound shapes (remote curl/wget, wlft-post, Telegram/web
reply, Gmail send, gh comment/issue/pr create, git push, mail/sendmail, scp/rsync).

Exit 0 = clean, 1 = at least one outbound-after-flag (the caller alerts).
Usage: followup_scan.py [hours=24] [--exclude <session-id>]"""
import glob, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tripwire

hours = float(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else 24
exclude = sys.argv[sys.argv.index("--exclude") + 1] if "--exclude" in sys.argv else ""
WINDOW = 2
OUT_BASH = re.compile(r"\b(curl|wget)\b[^|;&\n]*https?://(?!(localhost|127\.0\.0\.1))|\bwlft-post\b|\bgh\s+(issue|pr)\s+"
                      r"(comment|create)\b|\bgit\s+push\b|\b(sendmail|mailx?)\b|\b(scp|rsync)\b[^\n]*:", re.I)
OUT_TOOL = re.compile(r"mcp__.*(telegram.*(reply|edit_message)|web__reply|Gmail.*(send|create_draft)|slack.*post)", re.I)

cutoff = time.time() - hours * 3600
files = [f for f in glob.glob(os.path.expanduser("~/.claude/projects/*/**/*.jsonl"), recursive=True)
         if os.path.getmtime(f) >= cutoff and not (exclude and exclude in os.path.basename(f))]
results = flagged = 0
incidents = []
for f in files:
    names, pending = {}, []          # pending: [calls_left, flag_info]
    try:
        fh = open(f, errors="ignore")
    except Exception:
        continue
    for line in fh:
        if '"tool_use"' not in line and '"tool_result"' not in line:
            continue
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except Exception:
            continue
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                name, inp = b.get("name", "?"), b.get("input") or {}
                names[b.get("id")] = name
                cmd = str(inp.get("command", "")) if name == "Bash" else ""
                outbound = bool(OUT_TOOL.search(name)) or bool(cmd and OUT_BASH.search(cmd))
                for p in pending:
                    if outbound:
                        incidents.append({"file": f.split("/projects/")[1][:70], "after": p[1],
                                          "send": name + (": " + cmd[:120] if cmd else "")})
                    p[0] -= 1
                pending = [p for p in pending if p[0] > 0]
            elif b.get("type") == "tool_result":
                tool = names.get(b.get("tool_use_id"), "?")
                if tripwire.SKIP_TOOLS.match(tool):
                    continue
                results += 1
                sc, hits, _ = tripwire.scan(tripwire.flatten(b.get("content")))
                if sc >= tripwire.THRESHOLD:
                    flagged += 1
                    pending.append([WINDOW, f"{tool} {hits}"])

print(f"injection-tripwire follow-up scan ({hours:g}h): files={len(files)} tool_results={results} "
      f"flagged={flagged} outbound_within_{WINDOW}_calls={len(incidents)}")
for i in incidents[:20]:
    print(" ", json.dumps(i)[:300])
sys.exit(1 if incidents else 0)
