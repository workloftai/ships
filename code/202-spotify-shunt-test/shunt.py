#!/usr/bin/env python3
"""shunt.py - Claude Code PreToolUse hook (matcher: Read). Opt-in, fails open.

If the agent asks to Read a whole file over SHUNT_LINES lines (no offset/limit), deny the
read and hand back a cheap-model digest with line numbers instead, telling the agent to
re-read only the ranges it needs. Measured on our own code (see FINDINGS.md): digest +
ranged reads kept 93/96 answers right for 45% of the main-model tokens; digest alone kept 63/96.

Env:
  SHUNT_LINES   threshold, default 350 (Spotify's number)
  SHUNT_MODE    "enforce" (deny + digest) or "advisory" (log only, allow). Default advisory.
  SHUNT_MODEL   reader model, default claude-haiku-5-5
Digests are cached by content hash in ~/.cache/shunt/. Any error => allow the read.
"""
import hashlib, json, os, sys, time

LINES = int(os.environ.get("SHUNT_LINES", "350"))
MODE = os.environ.get("SHUNT_MODE", "advisory")
MODEL = os.environ.get("SHUNT_MODEL", "claude-haiku-5-5")
CACHE = os.path.expanduser("~/.cache/shunt")
LOG = os.path.join(CACHE, "shunt.log")
SKIP_EXT = (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ipynb", ".webp")

PROMPT = """You are a bulk-reader worker. Another engineer agent will NOT see this file, only your digest.
Write a navigational digest (max 500 words): purpose; each top-level function/class with its line
range and one-line behaviour; key constants/config with their values; side effects (files, network,
env vars, DB). Cite line numbers.

FILE {path}:
{body}"""


def log(rec):
    os.makedirs(CACHE, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": int(time.time()), **rec}) + "\n")


def digest(path, text):
    key = hashlib.sha256(text.encode()).hexdigest()[:24]
    cp = os.path.join(CACHE, key + ".md")
    if os.path.exists(cp):
        return open(cp).read(), True
    import anthropic
    body = "\n".join(f"{i:5d}  {l}" for i, l in enumerate(text.splitlines(), 1))
    r = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=6000,
        messages=[{"role": "user", "content": PROMPT.format(path=path, body=body)}])
    out = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    os.makedirs(CACHE, exist_ok=True)
    open(cp, "w").write(out)
    return out, False


def main():
    ev = json.load(sys.stdin)
    if ev.get("tool_name") != "Read":
        return
    inp = ev.get("tool_input") or {}
    path = inp.get("file_path", "")
    if inp.get("offset") or inp.get("limit") or path.lower().endswith(SKIP_EXT) or not os.path.isfile(path):
        return
    text = open(path, errors="ignore").read()
    n = text.count("\n") + 1
    if n <= LINES:
        return
    if MODE != "enforce":
        log({"mode": "advisory", "path": path, "lines": n})
        return
    dg, cached = digest(path, text)
    log({"mode": "enforce", "path": path, "lines": n, "cached": cached})
    reason = (f"Shunt: {path} is {n} lines, so a full read was blocked to save context. "
              f"Here is a digest from a reader model (line numbers are real). For exact code, "
              f"edits or anything the digest does not settle, Read again with offset/limit on "
              f"just the lines you need.\n\n{dg}")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # fail open: never block work because the shunt broke
        try:
            log({"error": repr(e)[:200]})
        except Exception:
            pass
    sys.exit(0)
