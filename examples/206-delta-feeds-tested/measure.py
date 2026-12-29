#!/usr/bin/env python3
"""Delta-feed audit: how much of the context our UserPromptSubmit hooks inject is a repeat of something already
injected earlier in the SAME session? A delta feed would send only the new lines.

Reads real Claude Code transcripts (~/.claude/projects/-home-workloft/*.jsonl, last N days by mtime).
For each hook_success attachment on UserPromptSubmit, pulls the injected additionalContext, then per session:
  full  = every byte injected
  delta = only lines not already injected earlier in that session (tag lines like <playbook> ignored)
Tokens estimated at 4 chars/token. Prints per-hook totals and the sessions with the most waste.
Usage: measure.py [days=14]
"""
import glob, json, os, sys, time, collections

DAYS = float(sys.argv[1]) if len(sys.argv) > 1 else 14
ROOT = os.path.expanduser(os.environ.get("DF_ROOT", "~/.claude/projects/-home-workloft"))
cut = time.time() - DAYS * 86400
files = [f for f in glob.glob(f"{ROOT}/*.jsonl") if os.path.getmtime(f) >= cut]


def ctx_of(a):
    out = a.get("stdout") or ""
    try:
        j = json.loads(out)
        return (j.get("hookSpecificOutput") or {}).get("additionalContext") or ""
    except Exception:
        return a.get("content") or out


def hook_key(cmd):
    for k in ("playbooks/hook.py", "recipe-library/hook.py", "account-brief/hook.py", "recovered_state_prompt",
              "model_fallback_guard", "hook_task_event", "bob_status"):
        if k in cmd:
            return k
    return cmd[-40:]


def tag_key(c):
    import re
    m = re.match(r"\s*<([a-z_]+)", c)
    return "<" + (m.group(1) if m else "untagged") + ">"


import re as _re
# SAFE mode: by-design every-turn reminders are always re-sent (never deduped):
#   recovered_state_prompt (amnesia fix, inline every turn per Alfred) and the recipe-first rule lines (DAZZLE, HARD rule).
SAFE = os.environ.get("DF_SAFE") == "1"
KEEP_HOOK = _re.compile(r"recovered_state_prompt" if SAFE else r"(?!x)x")
KEEP_LINE = _re.compile(r"DAZZLE|^\d\. |Use OUR recipe|No recipe matched|RECIPE ROUTER VERDICT|first substantive reply|correlation_id") if SAFE else None
full = collections.Counter(); delta = collections.Counter(); fires = collections.Counter(); nz = collections.Counter()
sess_rows = []
nsess = 0
for f in files:
    seen = collections.defaultdict(set)   # per hook: lines already shown this session
    sf = sd = 0; prompts = 0
    try:
        lines = open(f, errors="ignore").read().splitlines()
    except Exception:
        continue
    for l in lines:
        if '"UserPromptSubmit"' not in l:
            continue
        try:
            d = json.loads(l)
        except Exception:
            continue
        a = d.get("attachment") or {}
        if a.get("hookEvent") != "UserPromptSubmit":
            continue
        if a.get("type") == "hook_success":
            items = [(hook_key(a.get("command") or ""), ctx_of(a))]
        elif a.get("type") == "hook_additional_context":
            cs = a.get("content") or []
            cs = cs if isinstance(cs, list) else [cs]
            items = [(tag_key(c), c) for c in cs if isinstance(c, str)]
        else:
            continue
        for k, c in items:
          fires[k] += 1
          if not c:
            continue
          nz[k] += 1
          full[k] += len(c); sf += len(c)
          new = 0
          for ln in c.splitlines():
              s = ln.strip()
              if not s or (s.startswith("<") and s.endswith(">")):
                  new += len(ln) + 1   # structure lines are kept, not counted as savings
                  continue
              if KEEP_HOOK.search(k) or (KEEP_LINE and KEEP_LINE.search(s)) or s not in seen[k]:
                  new += len(ln) + 1
                  seen[k].add(s)
          delta[k] += new; sd += new
    if sf:
        nsess += 1
        sess_rows.append((sf - sd, sf, sd, os.path.basename(f)[:8]))

T = lambda b: round(b / 4)
print(f"window: last {DAYS:g} days, transcripts scanned: {len(files)}, sessions with UserPromptSubmit context: {nsess}")
print(f"{'hook':28} {'fires':>6} {'nonempty':>8} {'full_tok':>9} {'delta_tok':>9} {'saved':>6}")
for k in sorted(full, key=lambda k: -full[k]):
    print(f"{k:28} {fires[k]:6} {nz[k]:8} {T(full[k]):9} {T(delta[k]):9} {100*(1-delta[k]/full[k]):5.1f}%")
F, D = sum(full.values()), sum(delta.values())
if F:
    print(f"{'TOTAL':28} {sum(fires.values()):6} {sum(nz.values()):8} {T(F):9} {T(D):9} {100*(1-D/F):5.1f}%")
sess_rows.sort(reverse=True)
print("top sessions by repeated tokens (repeat_tok, full_tok, delta_tok, session):")
for w, sf, sd, s in sess_rows[:5]:
    print(f"  {T(w):7} {T(sf):7} {T(sd):7} {s}")
