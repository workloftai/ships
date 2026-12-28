"""Mutation check: weaken one kernel rule at a time and confirm the explorer catches it."""
import json, asyncsafe as A
orig = A.Kernel.step
def m_no_turn_tag(self, ev):           # result check ignores turn tag
    if ev[0] == "result":
        _, t, c = ev
        ok = c in self.pending or not self.cancelled
        self.pending.pop(c, None); return ok
    return orig(self, ev)
def m_no_cancel_check(self, ev):       # authorize_launch ignores cancel
    if ev[0] == "authorize_launch":
        _, t, c = ev; self.inflight.add(c); return True
    return orig(self, ev)
def m_no_revoke(self, ev):             # cancel forgets to revoke in-flight tools
    r = orig(self, ev)
    return () if ev[0] == "cancel" else r
out = {}
for name, m in [("no_turn_tag", m_no_turn_tag), ("no_cancel_check", m_no_cancel_check), ("no_revoke", m_no_revoke)]:
    A.Kernel.step = m; tot = bad = 0; props = set()
    for s in ["S1_parallel_out_of_order","S2_cancel_mid_turn","S3_cancel_then_resubmit","S4_duplicate_delivery","S5_parallel_dup"]:
        n, b, c = A.explore("kernel", A.SCENARIOS[s]); tot += n; bad += b; props |= set(c)
    A.Kernel.step = orig
    out[name] = {"schedules": tot, "violating": bad, "caught": sorted(props)}
    print(name, out[name], flush=True)
json.dump(out, open("mutants.json","w"), indent=2)
