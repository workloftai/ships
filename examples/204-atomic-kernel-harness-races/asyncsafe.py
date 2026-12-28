#!/usr/bin/env python3
"""vHarness spike: async safety in agent harnesses, checked by exhaustive interleaving.

Paper: vHarness (arXiv 2612.20556). They prove async safety in Verus for a small
run-to-completion harness kernel. We do NOT reproduce the Verus proof. We reproduce
the core claim on a toy model: put the stateful control logic in an atomic kernel,
let async host code only ask the kernel at the commit point, and the classic harness
races disappear. We check it by enumerating EVERY schedule of small scenarios.

Three harness arms:
  naive   : results paired by position, no cancel re-checks (the "first draft" harness)
  patched : results paired by id, cancel/pending checked BEFORE each await (the usual
            bug-fix-by-bug-fix harness; still a time-of-check/time-of-use race)
  kernel  : vHarness-style split. One atomic kernel step per event; host I/O awaits
            happen outside; every effect (launch, context append) is authorised by the
            kernel at commit time against (turn, call id). Cancel revokes in-flight calls.

Async-safety properties (checked at the moment each effect happens):
  P1 launch_after_cancel  : a tool is launched for a turn that is already cancelled/over
  P2 write_after_cancel   : a tool's side effect (file write) lands after its turn was cancelled
  P3 stale_result         : a result is appended to context for a turn that is not the live one
  P4 mispaired            : a result is appended against the wrong call id
  P5 duplicate            : the same call's result is appended twice
  L1 lost_result (liveness): a live, uncancelled turn ends without one of its results
"""
import sys, time, json, itertools

# ---------------------------------------------------------------- world
class World:
    def __init__(self, arm, scenario):
        self.arm = arm
        self.sc = scenario
        self.turn = 1
        self.cancelled = set()          # turns that were cancelled
        self.calls_of_turn = {1: list(scenario["turns"][0])}
        self.call_turn = {c: 1 for c in scenario["turns"][0]}
        self.launched, self.killed, self.finished, self.posted = set(), set(), set(), {}
        self.context = []               # (turn_when_appended, slot_id, actual_id)
        self.violations = set()
        self.tasks = []                 # running handler generators
        self.fired = set()
        self.k = Kernel() if arm == "kernel" else None
        # naive/patched shared control state
        self.pending = []               # naive: ordered list; patched: list used as set
        self.status = "running"
        self.spawn(self.on_model_response(1, scenario["turns"][0]))

    def spawn(self, gen):
        self.tasks.append(gen)

    # ---- effects (where properties are checked)
    def launch(self, c):
        t = self.call_turn[c]
        if t in self.cancelled or t != self.turn:
            self.violations.add("P1_launch_after_cancel")
        self.launched.add(c)

    def tool_finishes(self, c):          # host-side: tool writes its file, then posts result
        t = self.call_turn[c]
        if t in self.cancelled:
            self.violations.add("P2_write_after_cancel")
        self.finished.add(c)

    def append(self, slot, actual):
        t_res = self.call_turn[actual]
        if t_res != self.turn or self.turn in self.cancelled:
            self.violations.add("P3_stale_result")
        if slot != actual:
            self.violations.add("P4_mispaired")
        if any(a == actual for (_, _, a) in self.context):
            self.violations.add("P5_duplicate")
        self.context.append((self.turn, slot, actual))

    # ---- handlers per arm
    def on_model_response(self, turn, calls):
        if self.arm == "naive":
            self.pending.extend(calls)
            for c in calls:
                yield                                  # await permission / sandbox prep
                self.launch(c)
        elif self.arm == "patched":
            self.pending.extend(calls)
            for c in calls:
                if self.status == "cancelled" or c not in self.pending:
                    return                             # check ...
                yield                                  # ... await ...
                self.launch(c)                         # ... use (TOCTOU)
        else:
            self.k.step(("calls", turn, tuple(calls)))
            for c in calls:
                yield                                  # await prep, outside the kernel
                if self.k.step(("authorize_launch", turn, c)):
                    self.launch(c)                     # synchronous with authorisation

    def on_result(self, c):
        turn_tag = self.call_turn[c]
        if self.arm == "naive":
            yield                                      # await output formatting
            if self.pending:
                self.append(self.pending.pop(0), c)    # positional pairing
        elif self.arm == "patched":
            if c not in self.pending:
                return
            yield
            if c in self.pending:
                self.pending.remove(c)
            self.append(c, c)
        else:
            yield
            if self.k.step(("result", turn_tag, c)):
                self.append(c, c)

    def on_cancel(self):
        t = self.turn
        self.cancelled.add(t)
        if self.arm == "kernel":
            revoke = self.k.step(("cancel", t))
            for c in revoke:                           # kernel says which in-flight calls to kill
                if c in self.launched and c not in self.finished:
                    self.killed.add(c)
        else:
            self.status = "cancelled"
            for c in list(self.pending):              # kill whatever is pending and launched now
                if c in self.launched and c not in self.finished:
                    self.killed.add(c)
            self.pending.clear()
        return
        yield

    def on_submit(self, calls):
        self.turn += 1
        t = self.turn
        self.calls_of_turn[t] = list(calls)
        for c in calls:
            self.call_turn[c] = t
        if self.arm == "kernel":
            self.k.step(("submit", t))
        else:
            self.status = "running"
            if self.arm == "naive":
                self.pending = []
        self.spawn(self.on_model_response(t, calls))
        return
        yield

    # ---- environment events (host / user), each fires at most once
    def env_events(self):
        ev = []
        allcalls = [c for t in self.sc["turns"] for c in t]
        for c in allcalls:
            if c in self.launched and c not in self.killed and c not in self.finished:
                ev.append(("finish", c))
            if c in self.finished and ("post", c) not in self.fired:
                ev.append(("post", c))
            if self.sc.get("dup") == c and ("post", c) in self.fired and ("dup", c) not in self.fired:
                ev.append(("dup", c))
        if self.sc.get("cancel") and ("cancel",) not in self.fired:
            ev.append(("cancel",))
        if len(self.sc["turns"]) > 1 and ("cancel",) in self.fired and ("submit",) not in self.fired:
            ev.append(("submit",))
        return [e for e in ev if e not in self.fired]

    def choices(self):
        return [("task", i) for i in range(len(self.tasks))] + [("env", e) for e in self.env_events()]

    def do(self, ch):
        kind, x = ch
        if kind == "task":
            g = self.tasks[x]
            try:
                next(g)
            except StopIteration:
                self.tasks.pop(x)
            return
        self.fired.add(x)
        if x[0] == "finish":
            self.tool_finishes(x[1])
        elif x[0] in ("post", "dup"):
            self.spawn(self.on_result(x[1]))
        elif x[0] == "cancel":
            self.spawn(self.on_cancel())
        elif x[0] == "submit":
            self.spawn(self.on_submit(self.sc["turns"][1]))

    def check_liveness(self):
        t = self.turn
        if t in self.cancelled:
            return
        got = {a for (tt, _, a) in self.context if tt == t}
        for c in self.calls_of_turn[t]:
            if c not in got:
                self.violations.add("L1_lost_result")


# ---------------------------------------------------------------- the kernel
class Kernel:
    """Run-to-completion per-session kernel. Every call is atomic (no awaits inside)."""
    __slots__ = ("turn", "cancelled", "pending", "inflight")

    def __init__(self):
        self.turn, self.cancelled, self.pending, self.inflight = 1, False, {}, set()

    def step(self, ev):
        op = ev[0]
        if op == "calls":
            _, t, calls = ev
            if t == self.turn and not self.cancelled:
                for c in calls:
                    self.pending[c] = t
            return None
        if op == "authorize_launch":
            _, t, c = ev
            ok = t == self.turn and not self.cancelled and self.pending.get(c) == t
            if ok:
                self.inflight.add(c)
            return ok
        if op == "result":
            _, t, c = ev
            ok = t == self.turn and not self.cancelled and self.pending.get(c) == t
            if ok:
                del self.pending[c]
                self.inflight.discard(c)
            return ok
        if op == "cancel":
            _, t = ev
            if t != self.turn:
                return ()
            self.cancelled = True
            revoke = tuple(self.inflight)
            self.pending.clear()
            self.inflight.clear()
            return revoke
        if op == "submit":
            _, t = ev
            self.turn, self.cancelled = t, False
            self.pending.clear()
            return None
        raise ValueError(op)


# ---------------------------------------------------------------- exhaustive explorer
def replay(arm, sc, sched):
    w = World(arm, sc)
    for ch in sched:
        w.do(ch)
    return w

def explore(arm, sc, cap=2_000_000):
    """DFS over every schedule. Choices are identified by value so replay is exact."""
    n = bad = 0
    counts = {}
    stack = [[]]
    while stack:
        sched = stack.pop()
        w = replay(arm, sc, sched)
        ch = w.choices()
        if not ch:
            w.check_liveness()
            n += 1
            if w.violations:
                bad += 1
                for v in w.violations:
                    counts[v] = counts.get(v, 0) + 1
            if n >= cap:
                break
            continue
        for c in ch:
            stack.append(sched + [c])
    return n, bad, counts

SCENARIOS = {
    "S1_parallel_out_of_order": {"turns": [["a", "b"]]},
    "S2_cancel_mid_turn":       {"turns": [["a", "b"]], "cancel": True},
    "S3_cancel_then_resubmit":  {"turns": [["a"], ["c"]], "cancel": True},
    "S4_duplicate_delivery":    {"turns": [["a"]], "dup": "a"},
    "S5_parallel_dup":          {"turns": [["a", "b"]], "dup": "a"},
    "S6_resubmit_two_calls":    {"turns": [["a", "b"], ["c"]], "cancel": True},
}

# ---------------------------------------------------------------- latency
def bench(n_turns=20000, calls_per_turn=5):
    """Cost of the kernel's bookkeeping per turn (all steps for one turn), in microseconds."""
    calls = tuple(f"c{i}" for i in range(calls_per_turn))
    k = Kernel()
    t0 = time.perf_counter()
    for t in range(1, n_turns + 1):
        k.step(("submit", t))
        k.step(("calls", t, calls))
        for c in calls:
            k.step(("authorize_launch", t, c))
        for c in calls:
            k.step(("result", t, c))
    dt = time.perf_counter() - t0
    return dt / n_turns * 1e6

if __name__ == "__main__":
    out = {"scenarios": {}, "latency": {}}
    arms = ["naive", "patched", "kernel"]
    for name, sc in SCENARIOS.items():
        out["scenarios"][name] = {}
        for arm in arms:
            t0 = time.time()
            n, bad, counts = explore(arm, sc)
            out["scenarios"][name][arm] = {"schedules": n, "violating": bad,
                                           "pct": round(100 * bad / n, 1) if n else 0,
                                           "by_property": dict(sorted(counts.items())),
                                           "secs": round(time.time() - t0, 2)}
            print(f"{name:28s} {arm:8s} schedules={n:7d} violating={bad:7d} ({out['scenarios'][name][arm]['pct']:5.1f}%) {counts}", flush=True)
    for cpt in (1, 5, 20):
        us = min(bench(calls_per_turn=cpt) for _ in range(3))
        out["latency"][f"{cpt}_calls_per_turn_us"] = round(us, 2)
        print(f"kernel overhead, {cpt:2d} calls/turn: {us:.2f} us per turn")
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "results.json", "w"), indent=2)
