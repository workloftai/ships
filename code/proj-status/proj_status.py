#!/usr/bin/env python3
"""
proj-status: one answer to "where is <project> at?".

Pulls together, for one repo:
  * worktrees and local branches with unmerged work (and which look ready to merge)
  * uncommitted changes on the main checkout
  * open merge requests (GitLab) / pull requests (GitHub)
  * bob-bg background jobs that touched the repo (running, or failed recently)
  * Gary board items for the project (blocked = waiting on Alfred)

and leads with a "Needs you" list, so the first three lines are the decisions.

Read-only. Never merges, pushes or edits anything.

USAGE
  proj-status <project|path> [--json] [--days N]
  proj-status site
  proj-status ~/workloft-site --days 3
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path.home()
BOB_BG_JOBS = HOME / "bob-bg" / "jobs"
GARY_DIR = HOME / "gary"

# Product names that don't match their directory. Everything else resolves to ~/<name>.
ALIASES = {
    # "product-name": {"path": HOME / "repo-dir", "tags": ["board-tag"], "words": ["title-keyword"]},
    "site": {"path": HOME / "workloft-site", "tags": ["site"], "words": ["workloft-site", "workloft.ai"]},
    "ships": {"path": HOME / "ships-oss", "tags": ["ship"], "words": ["ships-oss"]},
}

STALE_DAYS = 7


def sh(args: list[str], cwd: Path | None = None) -> str:
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=30)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def resolve(name: str) -> tuple[str, Path, list[str], list[str]]:
    key = name.lower().strip()
    if key in ALIASES:
        a = ALIASES[key]
        return key, a["path"], a["tags"], a["words"]
    p = Path(os.path.expanduser(name))
    if not p.is_absolute():
        p = HOME / name
    base = p.name.lower()
    return base, p, [base], [base]


# ---------- git ----------

def default_branch(repo: Path) -> str:
    ref = sh(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], repo)
    if ref:
        return ref.split("/", 1)[1]
    for b in ("main", "master"):
        if sh(["git", "rev-parse", "--verify", "--quiet", b], repo):
            return b
    return "main"


def age_days(ts: str) -> float:
    try:
        return (datetime.now(timezone.utc) - datetime.fromtimestamp(int(ts), timezone.utc)).total_seconds() / 86400
    except Exception:
        return 0.0


def fmt_age(days: float) -> str:
    if days < 1:
        return f"{int(days * 24)}h"
    return f"{int(days)}d"


def dirty_count(path: Path) -> tuple[int, int]:
    out = sh(["git", "status", "--porcelain"], path)
    lines = [l for l in out.splitlines() if l]
    untracked = sum(1 for l in lines if l.startswith("??"))
    return len(lines) - untracked, untracked


def git_state(repo: Path) -> dict:
    main = default_branch(repo)
    current = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo)
    modified, untracked = dirty_count(repo)
    upstream = sh(["git", "rev-list", "--left-right", "--count", f"{main}...origin/{main}"], repo)
    ahead = behind = 0
    if upstream:
        ahead, behind = (int(x) for x in upstream.split())

    # worktrees
    worktrees = []
    cur: dict = {}
    for line in sh(["git", "worktree", "list", "--porcelain"], repo).splitlines() + [""]:
        if not line:
            if cur:
                worktrees.append(cur)
            cur = {}
            continue
        k, _, v = line.partition(" ")
        cur[k] = v or True
    wt_by_branch = {}
    for w in worktrees:
        br = str(w.get("branch", "")).replace("refs/heads/", "")
        if br:
            wt_by_branch[br] = w["worktree"]

    # local branches with commits not on main
    branches = []
    fmt = "%(refname:short)\t%(committerdate:unix)\t%(subject)"
    for line in sh(["git", "for-each-ref", f"--format={fmt}", "refs/heads"], repo).splitlines():
        name, ts, subject = (line.split("\t") + ["", ""])[:3]
        if name == main:
            continue
        counts = sh(["git", "rev-list", "--left-right", "--count", f"{main}...{name}"], repo)
        if not counts:
            continue
        behind_main, ahead_main = (int(x) for x in counts.split())
        if ahead_main == 0:
            continue  # fully merged, nothing to decide
        wt = wt_by_branch.get(name)
        wmod = wunt = 0
        if wt and Path(wt) != repo:
            wmod, wunt = dirty_count(Path(wt))
        age = age_days(ts)
        if wmod or wunt:
            state = "in progress (uncommitted work)"
        elif age > STALE_DAYS:
            state = "stale"
        elif behind_main == 0:
            state = "ready to merge (clean, up to date with main)"
        else:
            state = f"needs rebase ({behind_main} behind {main})"
        branches.append({
            "branch": name, "ahead": ahead_main, "behind": behind_main,
            "worktree": wt, "dirty": wmod, "untracked": wunt,
            "age_days": round(age, 1), "last": subject[:70], "state": state,
        })
    branches.sort(key=lambda b: b["age_days"])

    origin = sh(["git", "remote", "get-url", "origin"], repo)
    return {
        "main": main, "current": current, "modified": modified, "untracked": untracked,
        "ahead_origin": ahead, "behind_origin": behind, "branches": branches,
        "worktree_count": len(worktrees), "origin": origin,
    }


# ---------- merge requests ----------

def parse_remote(url: str) -> tuple[str, str] | None:
    m = re.search(r"(gitlab\.com|github\.com)[:/](.+?)(?:\.git)?$", url or "")
    return (m.group(1), m.group(2)) if m else None


def http_json(url: str, headers: dict) -> list | dict | None:
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"_error": str(e)[:120]}


def open_mrs(origin: str) -> dict:
    parsed = parse_remote(origin)
    if not parsed:
        return {"host": None, "items": [], "note": "no GitLab/GitHub remote"}
    host, slug = parsed
    if host == "gitlab.com":
        tok = os.environ.get("GITLAB_TOKEN")
        if not tok:
            return {"host": host, "items": [], "note": "GITLAB_TOKEN not set (run via envq run --)"}
        url = f"https://gitlab.com/api/v4/projects/{urllib.parse.quote(slug, safe='')}/merge_requests?state=opened&per_page=20"
        data = http_json(url, {"PRIVATE-TOKEN": tok})
        if isinstance(data, dict):
            return {"host": host, "items": [], "note": f"GitLab API: {data.get('_error', data)}"}
        return {"host": host, "items": [{
            "id": f"!{m['iid']}", "title": m["title"][:70], "branch": m["source_branch"],
            "draft": m.get("draft", False), "conflicts": m.get("has_conflicts", False),
            "age_days": round((datetime.now(timezone.utc) - datetime.fromisoformat(m["created_at"].replace("Z", "+00:00"))).total_seconds() / 86400, 1),
        } for m in data]}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    data = http_json(f"https://api.github.com/repos/{slug}/pulls?state=open&per_page=20", headers)
    if isinstance(data, dict):
        return {"host": host, "items": [], "note": f"GitHub API: {data.get('_error', data)}"}
    return {"host": host, "items": [{
        "id": f"#{p['number']}", "title": p["title"][:70], "branch": p["head"]["ref"],
        "draft": p.get("draft", False), "conflicts": False,
        "age_days": round((datetime.now(timezone.utc) - datetime.fromisoformat(p["created_at"].replace("Z", "+00:00"))).total_seconds() / 86400, 1),
    } for p in data]}


# ---------- bob-bg ----------

def bg_jobs(repo: Path, words: list[str], days: int) -> list[dict]:
    if not BOB_BG_JOBS.is_dir():
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    needles = [str(repo), str(repo).replace(str(HOME), "~")] + words
    out = []
    for f in BOB_BG_JOBS.glob("*.json"):
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        hay = f"{j.get('cmd', '')} {j.get('label', '')}".lower()
        if not any(n.lower() in hay for n in needles):
            continue
        when = j.get("ended") or j.get("started") or j.get("created")
        try:
            t = datetime.fromisoformat(when)
        except Exception:
            continue
        if j.get("status") == "running" or t >= cutoff:
            out.append({"id": j["id"], "label": j.get("label", ""), "status": j.get("status"),
                        "rc": j.get("rc"), "when": t.strftime("%d %b %H:%M")})
    out.sort(key=lambda j: j["id"], reverse=True)
    return out


# ---------- Gary board ----------

def word_hit(word: str, text: str) -> bool:
    """Whole-word match only, and never for short generic names ("repo", "app")."""
    if len(word) < 5:
        return False
    return re.search(rf"(?<![\w-]){re.escape(word.lower())}(?![\w-])", text) is not None


def board(tags: list[str], words: list[str]) -> list[dict]:
    if not (GARY_DIR / "db.py").exists():
        return []
    sys.path.insert(0, str(GARY_DIR))
    try:
        import db  # type: ignore
    except Exception:
        return []
    rows = []
    for status in ("blocked", "in_progress", "open"):
        try:
            items = db.list_todos(status=status, limit=200)
        except Exception:
            continue
        for r in items:
            title = (r.get("title") or "").lower()
            if (r.get("tag") or "").lower() in tags or any(word_hit(w, title) for w in words):
                rows.append({"id": r["id"][:8], "status": status, "title": r["title"][:90],
                             "due": (r.get("due_at") or "")[:10], "next": (r.get("next_step") or "")[:90]})
    return rows


# ---------- report ----------

def report(name: str, repo: Path, tags: list[str], words: list[str], days: int) -> dict:
    out: dict = {"project": name, "repo": str(repo), "generated": datetime.now().strftime("%a %d %b %H:%M")}
    if (repo / ".git").exists():
        g = git_state(repo)
        out["git"] = g
        out["mrs"] = open_mrs(g["origin"])
    else:
        out["git"] = None
        out["mrs"] = {"items": [], "note": "not a git repo"}
    out["jobs"] = bg_jobs(repo, words, days)
    out["board"] = board(tags, words)

    needs = []
    for b in out["board"]:
        if b["status"] == "blocked":
            needs.append(f"Board {b['id']}: {b['title']}")
    for m in out["mrs"]["items"]:
        flag = " (conflicts)" if m["conflicts"] else " (draft)" if m["draft"] else ""
        needs.append(f"Review MR {m['id']}{flag}: {m['title']}")
    g = out["git"]
    if g:
        for b in g["branches"]:
            if b["state"].startswith("ready"):
                needs.append(f"Merge {b['branch']} (+{b['ahead']}): {b['last']}")
            elif b["state"] == "stale":
                needs.append(f"Merge or delete stale {b['branch']} (+{b['ahead']}, {fmt_age(b['age_days'])} old)")
        if g["ahead_origin"]:
            needs.append(f"Push: {g['main']} is {g['ahead_origin']} commit(s) ahead of origin")
    for j in out["jobs"]:
        if j["status"] == "failed":
            needs.append(f"Failed job {j['label']} ({j['when']}): bob-bg show {j['id']}")
    out["needs_you"] = needs
    return out


def render(r: dict) -> str:
    L = [f"📍 {r['project']} status, {r['generated']}", ""]
    needs = r["needs_you"]
    L.append(f"Needs you ({len(needs)}):" if needs else "Needs you: nothing. All quiet.")
    L += [f"  • {n}" for n in needs[:12]]
    if len(needs) > 12:
        L.append(f"  … and {len(needs) - 12} more")

    g = r["git"]
    if g:
        L += ["", f"Repo: {r['repo']} on {g['current']}"]
        dirt = []
        if g["modified"]:
            dirt.append(f"{g['modified']} modified")
        if g["untracked"]:
            dirt.append(f"{g['untracked']} untracked")
        L.append("  Working tree: " + (", ".join(dirt) if dirt else "clean"))
        if g["behind_origin"]:
            L.append(f"  {g['main']} is {g['behind_origin']} behind origin (pull)")
        if g["branches"]:
            L.append(f"  Unmerged branches ({len(g['branches'])}, {g['worktree_count']} worktree(s)):")
            for b in g["branches"]:
                wt = " [worktree]" if b["worktree"] else ""
                L.append(f"    {b['branch']}{wt}: +{b['ahead']}, {fmt_age(b['age_days'])} old, {b['state']}")
        else:
            L.append("  No unmerged branches.")

    mrs = r["mrs"]
    if mrs["items"]:
        L += ["", f"Open MRs ({len(mrs['items'])}):"]
        L += [f"  {m['id']} {m['title']} ({m['branch']}, {fmt_age(m['age_days'])})" for m in mrs["items"]]
    elif mrs.get("note"):
        L += ["", f"MRs: {mrs['note']}"]
    else:
        L += ["", "Open MRs: none"]

    if r["jobs"]:
        L += ["", "Background jobs:"]
        icon = {"running": "⏳", "done": "✅", "failed": "❌"}
        L += [f"  {icon.get(j['status'], '•')} {j['label']} ({j['when']})" for j in r["jobs"][:8]]

    if r["board"]:
        active = [b for b in r["board"] if b["status"] != "blocked"]
        if active:
            L += ["", f"Board ({len(active)} open or in progress):"]
            for b in active[:8]:
                mark = "▶" if b["status"] == "in_progress" else "·"
                L.append(f"  {mark} {b['id']} {b['title']}")
            if len(active) > 8:
                L.append(f"  … and {len(active) - 8} more (gary list --tag {r['project']})")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description="One-reply status for a project: branches, MRs, jobs, board.")
    ap.add_argument("project", help="project name (e.g. site) or repo path")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--days", type=int, default=2, help="how far back to show finished jobs (default 2)")
    a = ap.parse_args()
    name, repo, tags, words = resolve(a.project)
    if not repo.exists():
        print(f"No such project or path: {repo}", file=sys.stderr)
        return 2
    r = report(name, repo, tags, words, a.days)
    print(json.dumps(r, indent=2, default=str) if a.json else render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
