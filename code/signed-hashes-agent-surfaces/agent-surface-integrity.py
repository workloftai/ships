#!/usr/bin/env python3
"""
agent-surface-integrity.py -- signed hash baseline of every place an agent or
git can be told to RUN something on this box. Read-only on the scanned trees.

Added 2026-12-16 (loop item 6bdd402c, fleet build "AI Hulud IoC sweep").

Why: agent-config-scan.py hashes instruction FILES, but only alerts when a new or
changed file trips a whole-file IoC. Three execution surfaces sat outside it:
  * hook COMMANDS in ~/.claude/settings*.json and each repo's .claude/settings*.json,
    and the scripts those commands point at when they live outside .claude/hooks/
  * MCP server entries (~/.claude.json global + per-project, every .mcp.json):
    type, url, command, args (env/header VALUES are never read into the baseline)
  * git hooks (.git/hooks/* minus *.sample) and core.hooksPath (repo + ~/.gitconfig)
A stolen GitLab/GitHub token can push any of these, and the next `git pull`,
`claude` session or MCP start runs it with Bob's credentials in reach.

How it judges a change: per-surface sha256 plus a 0700 text snapshot. On a change
only the ADDED lines are checked, so editing a hook that already uses curl does
not alert; adding a curl does. Classes on added lines:
  REMOTE  fetch / download / remote package exec (curl, wget, nc, /dev/tcp, npx -y,
          uvx, pip install, git clone, a URL)
  EXEC    pipe-to-shell, eval, base64-decode-exec
  CREDS   ~/.ssh, keys, .env, cloud credential files, named tokens
Severity HIGH (exit 1, alert) = any class hit, a NEW git hook, a changed
core.hooksPath, or a baseline whose HMAC signature no longer verifies.
Everything else is INFO: logged, journalled, auto-adopted. HIGH is never
auto-adopted; bless with --approve after review. Matched text is never printed,
only the surface key and the classes, so an alert cannot carry a payload.

Modes: (default) scan | --approve | --coverage | --json | --home DIR (fixture tests)
"""
import argparse
import difflib
import hashlib
import hmac
import json
import os
import re
import shlex
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument("--home", default=os.path.expanduser("~"))
ap.add_argument("--state", default=None)
ap.add_argument("--approve", action="store_true")
ap.add_argument("--coverage", action="store_true")
ap.add_argument("--json", action="store_true")
ARGS = ap.parse_args()

HOME = os.path.abspath(ARGS.home)
STATE = ARGS.state or os.path.join(HOME, "security", "agent-config-state", "surface-integrity")
BASE = os.path.join(STATE, "baseline.json")
SIG = os.path.join(STATE, "baseline.sig")
SNAP = os.path.join(STATE, "snap")
JOURNAL = os.path.join(STATE, "adoptions.jsonl")
KEYF = os.path.join(HOME, ".config", "workloft", "asi.key")
OLD_BASELINE = os.path.join(HOME, "security", "agent-config-state", "agent-config-baseline.json")
MAX_TEXT = 2 * 1024 * 1024
PRUNE = {"node_modules", ".next", "dist", "build", "venv", ".venv", "__pycache__",
         "vendor", ".pnpm-store", ".npm", ".local", ".cache", "snap"}

REMOTE = re.compile(r"\b(curl|wget|ncat|netcat|nc|telnet|scp|invoke-webrequest|iwr)\b"
                    r"|/dev/tcp/|\bnpx\s+(-y|--yes)\b|\buvx\b|\bbunx\b|\bpip3?\s+install\b"
                    r"|\bgit\s+clone\b|\brequests\.(get|post)\b|\burlopen\b|https?://", re.I)
EXEC = re.compile(r"\|\s*(sh|bash|zsh|python[0-9.]*|node|perl)\b|\beval\b|base64\s+-+d"
                  r"|\bexec\s*\(|os\.system|shell\s*=\s*True", re.I)
CREDS = re.compile(r"~/\.ssh|\.ssh/|id_rsa|id_ed25519|\.env\b|\.aws/|\.config/gcloud|\.netrc"
                   r"|\.git-credentials|\.npmrc|\bcredentials\b|PRIVATE KEY|GITLAB_TOKEN"
                   r"|VERCEL_TOKEN|SUPABASE_SERVICE|ANTHROPIC_API_KEY|GITHUB_TOKEN|NPM_TOKEN", re.I)


def read_text(p):
    try:
        if os.path.getsize(p) > MAX_TEXT:
            return None
        with open(p, "rb") as f:
            b = f.read()
    except OSError:
        return None
    if b"\0" in b[:8192]:
        return None                      # binary: hash only
    return b.decode("utf-8", "replace")


def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()


def load_json(p):
    try:
        with open(p) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def repos():
    out = set()
    for dp, dn, fn in os.walk(HOME):
        if ".git" in dn:
            out.add(dp)
        dn[:] = [d for d in dn if d not in PRUNE and d != ".git"]
        if dp[len(HOME):].count(os.sep) > 5:
            dn[:] = []
    return sorted(out)


def script_paths(cmd, base=None):
    """Files a command line points at (absolute / ~ / $HOME paths, or paths
    relative to the repo that owns the settings file, e.g. .claude/setup.mjs)."""
    try:
        toks = shlex.split(cmd)
    except ValueError:
        toks = cmd.split()
    out = []
    for t in toks:
        for part in re.split(r"[;&|]+", t):
            part = part.replace("$HOME", HOME).replace("${HOME}", HOME)
            if part.startswith("~/"):
                part = os.path.join(HOME, part[2:])
            if part.startswith("$CLAUDE_PROJECT_DIR/") and base:
                part = os.path.join(base, part.split("/", 1)[1])
            if not part.startswith("/") and base and "/" in part:
                part = os.path.join(base, part)
            if part.startswith("/") and os.path.isfile(part):
                out.append(os.path.realpath(part))
    return out


def surfaces():
    S = {}

    def add_file(kind, p):
        p = os.path.realpath(p)
        key = f"{kind}:{p}"
        if key in S or not os.path.isfile(p):
            return
        try:
            S[key] = {"sha": file_sha(p), "text": read_text(p)}
        except OSError:
            pass

    def add_text(key, text):
        S[key] = {"sha": hashlib.sha256(text.encode()).hexdigest(), "text": text}

    rs = repos()
    settings = [os.path.join(HOME, ".claude", f) for f in ("settings.json", "settings.local.json")]
    for r in rs:
        for f in ("settings.json", "settings.local.json"):
            settings.append(os.path.join(r, ".claude", f))
    for sp in settings:
        base = os.path.dirname(os.path.dirname(sp))
        d = load_json(sp)
        if not isinstance(d, dict):
            continue
        for ev, groups in (d.get("hooks") or {}).items():
            for gi, g in enumerate(groups or []):
                for hi, h in enumerate((g or {}).get("hooks", [])):
                    cmd = h.get("command") or json.dumps(h, sort_keys=True)
                    add_text(f"hook:{sp}#{ev}/{g.get('matcher', '')}/{gi}.{hi}", cmd)
                    for s in script_paths(cmd, base):
                        add_file("hookscript", s)
        for name, m in (d.get("mcpServers") or {}).items():
            add_mcp(S, add_text, add_file, f"mcp:{sp}#{name}", m)

    cj = load_json(os.path.join(HOME, ".claude.json")) or {}
    for name, m in (cj.get("mcpServers") or {}).items():
        add_mcp(S, add_text, add_file, f"mcp:~/.claude.json#global/{name}", m)
    for proj, pv in (cj.get("projects") or {}).items():
        for name, m in ((pv or {}).get("mcpServers") or {}).items():
            add_mcp(S, add_text, add_file, f"mcp:~/.claude.json#{proj}/{name}", m)
    for r in rs + [HOME]:
        mj = load_json(os.path.join(r, ".mcp.json")) or {}
        for name, m in (mj.get("mcpServers") or {}).items():
            add_mcp(S, add_text, add_file, f"mcp:{r}/.mcp.json#{name}", m)

    # user-level services/timers: the persistence route the worm's monitor uses
    for ud in (os.path.join(HOME, ".config", "systemd", "user"),
               os.path.join(HOME, "Library", "LaunchAgents")):
        if os.path.isdir(ud):
            for dp, dn, fns in os.walk(ud):
                for fn in fns:
                    if fn.endswith((".service", ".timer", ".plist")):
                        add_file("userunit", os.path.join(dp, fn))

    hp_re = re.compile(r"^\s*hooksPath\s*=\s*(.+?)\s*$", re.M | re.I)
    gc = read_text(os.path.join(HOME, ".gitconfig")) or ""
    for v in hp_re.findall(gc):
        add_text("githookspath:~/.gitconfig", v)
    for r in rs:
        hd = os.path.join(r, ".git", "hooks")
        if os.path.isdir(hd):
            for fn in sorted(os.listdir(hd)):
                if not fn.endswith(".sample"):
                    add_file("githook", os.path.join(hd, fn))
        cfg = read_text(os.path.join(r, ".git", "config")) or ""
        for v in hp_re.findall(cfg):
            add_text(f"githookspath:{r}", v)
            hp = v if v.startswith("/") else os.path.join(r, v)
            if os.path.isdir(hp):
                for fn in sorted(os.listdir(hp)):
                    add_file("githook", os.path.join(hp, fn))
    return S


def add_mcp(S, add_text, add_file, key, m):
    if not isinstance(m, dict):
        return
    canon = {"type": m.get("type", "stdio"), "url": m.get("url"), "command": m.get("command"),
             "args": m.get("args", []),
             "cmdline": " ".join([str(m.get("command") or "")] + [str(a) for a in m.get("args", [])]),
             "env_keys": sorted((m.get("env") or {}).keys()),
             "header_keys": sorted((m.get("headers") or {}).keys())}
    add_text(key, json.dumps(canon, sort_keys=True, indent=0))
    for t in [m.get("command") or ""] + [str(a) for a in m.get("args", [])]:
        if t.startswith("/") and os.path.isfile(t) and os.path.getsize(t) < MAX_TEXT:
            add_file("mcpscript", t)


def key_bytes():
    if not os.path.exists(KEYF):
        os.makedirs(os.path.dirname(KEYF), exist_ok=True)
        fd = os.open(KEYF, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, os.urandom(32).hex().encode())
        os.close(fd)
    with open(KEYF, "rb") as f:
        return f.read().strip()


def sign(blob):
    return hmac.new(key_bytes(), blob, hashlib.sha256).hexdigest()


def snap_path(key):
    return os.path.join(SNAP, hashlib.sha256(key.encode()).hexdigest()[:32])


def save(base, S):
    os.makedirs(SNAP, mode=0o700, exist_ok=True)
    os.chmod(STATE, 0o700)
    for k in base:
        t = S.get(k, {}).get("text")
        if t is not None:
            with open(snap_path(k), "w") as f:
                f.write(t)
    blob = json.dumps(base, sort_keys=True, indent=0).encode()
    with open(BASE, "wb") as f:
        f.write(blob)
    with open(SIG, "w") as f:
        f.write(sign(blob))


def classes(text):
    return [n for n, rx in (("REMOTE", REMOTE), ("EXEC", EXEC), ("CREDS", CREDS)) if rx.search(text)]


def main():
    t0 = time.time()
    S = surfaces()
    cur = {k: v["sha"] for k, v in S.items()}
    kinds = {}
    for k in cur:
        kinds[k.split(":", 1)[0]] = kinds.get(k.split(":", 1)[0], 0) + 1

    if ARGS.coverage:
        old = load_json(OLD_BASELINE) or {}
        covered = 0
        for k in cur:
            kind, rest = k.split(":", 1)
            path = rest.split("#", 1)[0].replace("~/.claude.json", os.path.join(HOME, ".claude.json"))
            if kind in ("hook", "mcp"):
                covered += path in old           # file hashed, entry not judged on its own
            else:
                covered += os.path.realpath(path) in old
        print(json.dumps({"surfaces_after": len(cur), "by_kind": kinds,
                          "already_hashed_by_agent_config_scan": covered}, indent=1))
        return 0

    if ARGS.approve or not os.path.exists(BASE):
        save(cur, S)
        print(f"baseline signed: {len(cur)} surfaces {kinds}")
        return 0

    findings = []
    with open(BASE, "rb") as f:
        blob = f.read()
    sig = open(SIG).read().strip() if os.path.exists(SIG) else ""
    if not hmac.compare_digest(sig, sign(blob)):
        findings.append({"key": "baseline.json", "status": "TAMPERED", "sev": "HIGH",
                         "why": ["baseline signature does not verify"]})
    base = json.loads(blob)
    adopted = dict(base)
    for k, sha in cur.items():
        if base.get(k) == sha:
            continue
        status = "CHANGED" if k in base else "NEW"
        text = S[k]["text"]
        if text is None:
            added = ""
            why = ["binary changed"]
        else:
            old = ""
            if status == "CHANGED" and os.path.exists(snap_path(k)):
                old = open(snap_path(k)).read()
            added = "\n".join(l[1:] for l in difflib.ndiff(old.splitlines(), text.splitlines())
                              if l.startswith("+ "))
            why = classes(added)
        kind = k.split(":", 1)[0]
        if kind == "githook" and status == "NEW":
            why.append("new git hook")
        if kind == "userunit" and status == "NEW":
            why.append("new user service/agent (persistence)")
        if kind == "hook" and status == "NEW" and not k.startswith(f"hook:{HOME}/.claude/"):
            why.append("new project-level hook (arrives via git pull)")
        if kind == "githookspath":
            why.append("core.hooksPath set/changed")
        sev = "HIGH" if why and why != ["binary changed"] else "INFO"
        findings.append({"key": k, "status": status, "sev": sev, "why": why})
        if sev == "INFO":
            adopted[k] = sha
    for k in base:
        if k not in cur:
            findings.append({"key": k, "status": "MISSING", "sev": "INFO", "why": []})
            adopted.pop(k, None)
    infos = [f for f in findings if f["sev"] == "INFO"]
    highs = [f for f in findings if f["sev"] == "HIGH"]
    if infos and not any(f["status"] == "TAMPERED" for f in highs):
        keep = {k: base[k] for k in base if k in adopted and adopted[k] == base.get(k)}
        keep.update({k: adopted[k] for k in adopted})
        save(keep, {k: S[k] for k in S if k in keep and k not in {h["key"] for h in highs}})
        with open(JOURNAL, "a") as j:
            for f in infos:
                j.write(json.dumps({"ts": time.strftime("%FT%TZ", time.gmtime()), **f}) + "\n")
    if ARGS.json:
        print(json.dumps({"surfaces": len(cur), "findings": findings}, indent=1))
    else:
        print(f"{len(cur)} surfaces {kinds}; {len(highs)} HIGH, {len(infos)} INFO "
              f"(auto-adopted); {time.time() - t0:.2f}s")
        for f in highs + infos:
            print(f"  [{f['sev']}/{f['status']}] {f['key']} {','.join(f['why'])}")
    return 1 if highs else 0


if __name__ == "__main__":
    sys.exit(main())
