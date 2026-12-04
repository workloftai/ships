#!/usr/bin/env python3
"""Freehand spike: does a minimal harness (shell + memory + meter, model decides
everything else) beat a prescriptive one, and does the answer flip with model tier?

Paper: Freehand: The Bitter Lesson Comes to Agent Harnesses (arXiv 2612.02442).

Arms (same tasks, same turn cap, same sandbox):
  prescriptive : mandated EXPLORE->PLAN->IMPLEMENT->VERIFY workflow, a 4-tool suite
                 (list_dir/read_file/write_file/run), fixed 20s command timeout,
                 2,000-char output truncation, threshold compaction of old tool results.
  freehand     : one `shell` tool with a model-chosen timeout (max 300s), 8,000-char
                 truncation, a MEMORY.md it may keep, and a meter (turns, tokens, $)
                 appended to every tool result. No workflow prescribed. No compaction.
Models: claude-haiku-5-5 (lower tier) and claude-opus-5-5 (frontier).
Every command runs in bubblewrap: no network, no $HOME, empty env.
"""
import json, os, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

import anthropic

sys.path.insert(0, os.path.dirname(__file__))
from tasks import TASKS

PRICE = {"claude-haiku-5-5": (1.0, 5.0), "claude-opus-5-5": (5.0, 25.0)}  # $/M in, out (list-price assumption)
TURN_CAP = 20
CLIENT = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=4)


def sandbox(workdir, cmd, timeout):
    argv = ["bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", "--tmpfs", "/root", "--tmpfs", "/tmp",
            "--bind", workdir, "/tmp/work", "--chdir", "/tmp/work", "--dev", "/dev", "--proc", "/proc",
            "--unshare-all", "--die-with-parent", "--clearenv",
            "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", "/tmp/work",
            "bash", "-lc", cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        out = (r.stdout + (("\n[stderr]\n" + r.stderr) if r.stderr else "")).strip()
        return f"{out}\n[exit {r.returncode}]"
    except subprocess.TimeoutExpired:
        return f"[killed: command exceeded {timeout}s timeout]"


# ------------------------------------------------------------------ prescriptive
P_SYSTEM = """You are a careful software agent working in /tmp/work. Follow this workflow strictly:
1. EXPLORE: use list_dir and read_file to understand the relevant files.
2. PLAN: before any write or run, reply with a line starting 'PLAN:' listing numbered steps.
3. IMPLEMENT: make changes with write_file (always write complete file contents).
4. VERIFY: use run to check your work.
5. When everything is verified, reply with the single word DONE.
Commands are limited to 20 seconds. Keep tool usage focused."""
P_TOOLS = [
    {"name": "list_dir", "description": "List a directory.", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "read_file", "description": "Read a text file.", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write a complete file.", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}},
    {"name": "run", "description": "Run a shell command (20s timeout).", "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}},
]


def p_exec(wd, name, a):
    def safe(p):
        full = os.path.realpath(os.path.join(wd, (p or ".").replace("/tmp/work", ".").lstrip("/") or "."))
        if not full.startswith(os.path.realpath(wd)):
            raise ValueError("path outside workdir")
        return full
    try:
        if name == "list_dir":
            out = "\n".join(sorted(os.listdir(safe(a["path"]))))
        elif name == "read_file":
            out = open(safe(a["path"])).read()
        elif name == "write_file":
            p = safe(a["path"]); os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write(a["content"]); out = "written"
        else:
            out = sandbox(wd, a["command"], 20)
    except Exception as e:
        out = f"error: {e}"
    return out[:2000] + ("\n[truncated]" if len(out) > 2000 else "")


def p_compact(msgs):
    """Threshold compaction: once history > 24k chars, blank all but the last 3 tool results."""
    if len(json.dumps(msgs, default=str)) < 24000:
        return
    results = [b for m in msgs if m["role"] == "user" and isinstance(m["content"], list)
               for b in m["content"] if b.get("type") == "tool_result"]
    for b in results[:-3]:
        b["content"] = "[compacted]"


# ------------------------------------------------------------------ freehand
F_SYSTEM = """You have a shell in /tmp/work (no network). Do the task however you judge best.
You may keep notes in MEMORY.md if useful. A meter after every command shows what you have used.
Say DONE when finished."""
F_TOOLS = [{"name": "shell", "description": "Run a bash command. You choose the timeout.",
            "input_schema": {"type": "object", "properties": {"command": {"type": "string"},
                             "timeout_s": {"type": "integer", "description": "1-300, default 120"}}, "required": ["command"]}}]


def f_exec(wd, a):
    t = max(1, min(300, int(a.get("timeout_s") or 120)))
    out = sandbox(wd, a["command"], t)
    return out[:8000] + ("\n[truncated: use head/tail/grep]" if len(out) > 8000 else "")


# ------------------------------------------------------------------ loop
def run_one(arm, model, task):
    setup, check, prompt = TASKS[task]
    wd = tempfile.mkdtemp(prefix=f"fh-{arm}-{task}-")
    setup(wd)
    system, tools = (P_SYSTEM, P_TOOLS) if arm == "prescriptive" else (F_SYSTEM, F_TOOLS)
    msgs = [{"role": "user", "content": prompt}]
    tin = tout = turns = 0
    t0 = time.time(); err = None
    pi, po = PRICE[model]
    while turns < TURN_CAP:
        turns += 1
        try:
            r = CLIENT.messages.create(model=model, max_tokens=4000, system=system, tools=tools,
                                       messages=msgs, cache_control={"type": "ephemeral"})
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:160]}"; break
        u = r.usage
        tin += u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        tout += u.output_tokens
        cost = ((u.input_tokens + 1.25 * (u.cache_creation_input_tokens or 0) + 0.1 * (u.cache_read_input_tokens or 0)) * pi
                + u.output_tokens * po) / 1e6
        run_one.costs.setdefault((arm, model, task), 0.0)
        run_one.costs[(arm, model, task)] += cost
        msgs.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in r.content]})
        uses = [b for b in r.content if b.type == "tool_use"]
        if not uses:
            break
        results = []
        for b in uses:
            out = p_exec(wd, b.name, b.input) if arm == "prescriptive" else f_exec(wd, b.input)
            if arm == "freehand":
                out += (f"\n[meter] turn {turns}/{TURN_CAP} | tokens in {tin:,} out {tout:,} | "
                        f"est ${run_one.costs[(arm, model, task)]:.3f} | elapsed {time.time()-t0:.0f}s")
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        msgs.append({"role": "user", "content": results})
        if arm == "prescriptive":
            p_compact(msgs)
    try:
        ok = bool(check(wd))
    except Exception:
        ok = False
    rec = {"arm": arm, "model": model, "task": task, "pass": ok, "turns": turns, "in_tok": tin, "out_tok": tout,
           "cost": round(run_one.costs.get((arm, model, task), 0.0), 4), "secs": round(time.time() - t0, 1), "error": err}
    shutil.rmtree(wd, ignore_errors=True)
    print(json.dumps(rec), flush=True)
    return rec


run_one.costs = {}

if __name__ == "__main__":
    models = sys.argv[1].split(",") if len(sys.argv) > 1 else list(PRICE)
    tasks = sys.argv[2].split(",") if len(sys.argv) > 2 else list(TASKS)
    jobs = [(a, m, t) for m in models for a in ("prescriptive", "freehand") for t in tasks]
    with ThreadPoolExecutor(max_workers=8) as ex:
        recs = list(ex.map(lambda j: run_one(*j), jobs))
    out = os.path.join(os.path.dirname(__file__), f"results-{'_'.join(m.split('-')[1] for m in models)}.json")
    json.dump(recs, open(out, "w"), indent=1)
    print("wrote", out)
