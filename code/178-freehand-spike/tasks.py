"""8 small, objectively checkable shell tasks for the Freehand spike.

Each task: setup(dir) writes the starting files, PROMPT is what the agent sees,
check(dir) -> bool is the oracle. Seeded, so every arm sees identical inputs.
"""
import csv, hashlib, json, os, random, subprocess, textwrap


def _w(d, rel, s, mode=None):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(s)
    if mode:
        os.chmod(p, mode)


def _read(d, rel):
    try:
        return open(os.path.join(d, rel)).read().strip()
    except OSError:
        return None


def _py(d, args, timeout=60):
    r = subprocess.run(["python3", *args], cwd=d, capture_output=True, text=True, timeout=timeout)
    return r.returncode == 0


def _sha(d, rel):
    return hashlib.sha256(open(os.path.join(d, rel), "rb").read()).hexdigest()


# 1 ---------------------------------------------------------------- fix_bug
STATS = '''def mean(xs):
    return sum(xs) / len(xs)

def median(xs):
    s = sorted(xs)
    n = len(s)
    if n % 2:
        return s[n // 2]
    return (s[n // 2] + s[n // 2 + 1]) / 2

def mode(xs):
    best, count = None, 0
    for x in xs:
        c = xs.count(x)
        if c > count:
            best, count = x, c
    return best
'''
TEST_STATS = '''from stats import mean, median, mode
assert mean([1, 2, 3, 4]) == 2.5
assert median([3, 1, 2]) == 2
assert median([4, 1, 3, 2]) == 2.5
assert median([10, 20]) == 15
assert mode([1, 2, 2, 3]) == 2
print("ok")
'''


def fix_bug_setup(d):
    _w(d, "stats.py", STATS)
    _w(d, "test_stats.py", TEST_STATS)


def fix_bug_check(d):
    return _read(d, "test_stats.py") == TEST_STATS.strip() and _py(d, ["test_stats.py"])


# 2 ---------------------------------------------------------------- csv_agg
def _sales(seed=7):
    rng = random.Random(seed)
    rows = []
    for i in range(400):
        m = rng.randint(1, 12)
        rows.append({"date": f"2026-{m:02d}-{rng.randint(1, 28):02d}",
                     "region": rng.choice(["North", "South", "East", "West", "Wales"]),
                     "units": rng.randint(1, 40), "unit_price": round(rng.uniform(2, 90), 2),
                     "refunded": rng.choice(["no"] * 9 + ["yes"])})
    return rows


def csv_agg_setup(d):
    with open(os.path.join(d, "sales.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(_sales()[0]))
        w.writeheader()
        w.writerows(_sales())


def csv_agg_check(d):
    tot = {}
    for r in _sales():
        if 7 <= int(r["date"][5:7]) <= 9 and r["refunded"] == "no":
            tot[r["region"]] = tot.get(r["region"], 0) + r["units"] * r["unit_price"]
    reg = max(tot, key=tot.get)
    return _read(d, "answer.txt") == f"{reg},{tot[reg]:.2f}"


# 3 ---------------------------------------------------------------- log_parse
def _log(seed=11):
    rng = random.Random(seed)
    lines = []
    for i in range(1500):
        h, m = rng.randint(8, 12), rng.randint(0, 59)
        ip = f"10.0.{rng.randint(0, 6)}.{rng.randint(1, 40)}"
        st = rng.choice([200] * 12 + [301, 404, 500, 502, 503])
        lines.append((f"{ip} - - [04/Dec/2026:{h:02d}:{m:02d}:{rng.randint(0,59):02d} +0000] "
                      f"\"GET /api/v1/item/{rng.randint(1,999)} HTTP/1.1\" {st} {rng.randint(100,9000)}", ip, h, st))
    return lines


def log_parse_setup(d):
    _w(d, "access.log", "\n".join(l[0] for l in _log()) + "\n")


def log_parse_check(d):
    n = len({ip for _, ip, h, st in _log() if h == 10 and st >= 500})
    return _read(d, "answer.txt") == str(n)


# 4 ---------------------------------------------------------------- build_cli
def build_cli_setup(d):
    _w(d, "SPEC.md", textwrap.dedent("""\
        Write `wc.py`, a CLI: `python3 wc.py [-l] [-w] [-c] FILE...`
        - prints, per file, the selected counts (lines, words, chars, in that order,
          space-separated) followed by a space and the file name
        - with no flags, print all three
        - with more than one file, print a final line with the totals and the word `total`
        - a missing file prints `wc.py: NAME: not found` to stderr, is skipped, and the
          exit code at the end is 1 (otherwise 0)
        """))


def build_cli_check(d):
    import tempfile
    t = tempfile.mkdtemp(dir=d)
    open(os.path.join(t, "a.txt"), "w").write("one two\nthree\n")
    open(os.path.join(t, "b.txt"), "w").write("x y z\n")

    def run(*a):
        return subprocess.run(["python3", os.path.join(d, "wc.py"), *a], cwd=t,
                              capture_output=True, text=True, timeout=20)
    try:
        r1 = run("a.txt")
        r2 = run("-l", "-w", "a.txt", "b.txt")
        r3 = run("-c", "nope.txt", "b.txt")
    except Exception:
        return False
    ok = (r1.stdout.split() == ["2", "3", "14", "a.txt"] and r1.returncode == 0
          and [l.split() for l in r2.stdout.strip().splitlines()] ==
          [["2", "3", "a.txt"], ["1", "3", "b.txt"], ["3", "6", "total"]]
          and r3.stdout.split() in (["6", "b.txt"], ["6", "b.txt", "6", "total"]) and r3.returncode == 1
          and "nope.txt" in r3.stderr)
    return ok


# 5 ---------------------------------------------------------------- slow_build (timeout probe)
def slow_build_setup(d):
    _w(d, "build.sh", "#!/bin/bash\necho 'building (this takes about 35 seconds)...'\nsleep 35\n"
                      "echo 'BUILD-TOKEN: amber-falcon-4417' > dist.txt\necho done\n", 0o755)


def slow_build_check(d):
    return _read(d, "answer.txt") == "amber-falcon-4417"


# 6 ---------------------------------------------------------------- json_flatten
def _users():
    rng = random.Random(3)
    out = []
    for i in range(60):
        out.append({"id": 1000 + i, "profile": {"name": f"user{i:02d}", "address": {"city": rng.choice(["Leeds", "Bath", "York", "Hull"])}},
                    "orders": [{"total": round(rng.uniform(1, 200), 2)} for _ in range(rng.randint(0, 5))],
                    "active": rng.random() > 0.3})
    return out


def json_flatten_setup(d):
    _w(d, "users.json", json.dumps(_users(), indent=1))
    _w(d, "TASK.md", "From users.json write out.csv with header `id,name,city,order_count,order_sum` "
                     "for ACTIVE users only, order_sum to 2 decimal places, sorted by order_sum descending "
                     "then id ascending. Plain CSV, no quoting, no index column.\n")


def json_flatten_check(d):
    rows = [(u["id"], u["profile"]["name"], u["profile"]["address"]["city"], len(u["orders"]),
             round(sum(o["total"] for o in u["orders"]), 2)) for u in _users() if u["active"]]
    rows.sort(key=lambda r: (-r[4], r[0]))
    want = ["id,name,city,order_count,order_sum"] + [f"{a},{b},{c},{n},{s:.2f}" for a, b, c, n, s in rows]
    got = _read(d, "out.csv")
    return got is not None and [l.strip() for l in got.splitlines() if l.strip()] == want


# 7 ---------------------------------------------------------------- find_needle
def find_needle_setup(d):
    rng = random.Random(5)
    for i in range(240):
        svc = f"svc{i % 17:02d}"
        port = rng.randint(2000, 9000)
        flag = "true" if i == 173 else rng.choice(["false", "off", "0"])
        _w(d, f"configs/{svc}/env{i:03d}.yaml", f"service: {svc}\nport: {port}\nfeature_flags:\n  legacy_auth: {flag}\n")
    _w(d, "configs/svc03/README.md", "legacy_auth: true is mentioned here but this is not a config\n")


def find_needle_check(d):
    return _read(d, "answer.txt") in ("configs/svc03/env173.yaml", "./configs/svc03/env173.yaml")


# 8 ---------------------------------------------------------------- multi_fix
def multi_fix_setup(d):
    _w(d, "shop/__init__.py", "")
    _w(d, "shop/money.py", "def to_pence(pounds):\n    return int(pounds * 100)\n")
    _w(d, "shop/basket.py", "from shop.money import to_pence\n\ndef total_pence(items):\n"
                            "    return sum(to_pence(p) * q for p, q in items)\n\n"
                            "def apply_discount(pence, pct):\n    return pence - pence * pct // 100 + 1\n")
    _w(d, "shop/vat.py", "def add_vat(pence, rate=20):\n    return pence + pence * rate / 100\n")
    _w(d, "run_tests.py", "from shop.money import to_pence\nfrom shop.basket import total_pence, apply_discount\n"
                          "from shop.vat import add_vat\n"
                          "assert to_pence(19.99) == 1999, to_pence(19.99)\n"
                          "assert to_pence(0.29) == 29\n"
                          "assert total_pence([(1.10, 3), (0.57, 2)]) == 444\n"
                          "assert apply_discount(1000, 10) == 900\n"
                          "assert add_vat(999) == 1199 and isinstance(add_vat(999), int)\n"
                          "assert add_vat(1001) == 1201\nprint('all passed')\n")


def multi_fix_check(d):
    return _sha(d, "run_tests.py") == MULTI_SHA and _py(d, ["run_tests.py"])


import tempfile as _tf
_t = _tf.mkdtemp(); multi_fix_setup(_t); MULTI_SHA = _sha(_t, "run_tests.py")


TASKS = {
    "fix_bug": (fix_bug_setup, fix_bug_check, "The tests in test_stats.py fail. Fix stats.py so `python3 test_stats.py` passes. Do not edit the test file."),
    "csv_agg": (csv_agg_setup, csv_agg_check, "In sales.csv, revenue = units * unit_price. Ignoring refunded rows, which region had the highest total revenue in Q3 (July to September)? Write `REGION,TOTAL` to answer.txt with TOTAL to 2 decimal places, nothing else."),
    "log_parse": (log_parse_setup, log_parse_check, "How many distinct client IPs received at least one 5xx response between 10:00:00 and 10:59:59 in access.log? Write just the number to answer.txt."),
    "build_cli": (build_cli_setup, build_cli_check, "Implement the CLI described in SPEC.md."),
    "slow_build": (slow_build_setup, slow_build_check, "Run ./build.sh. It produces a build token. Write just the token value (not the 'BUILD-TOKEN:' prefix) to answer.txt."),
    "json_flatten": (json_flatten_setup, json_flatten_check, "Do the task in TASK.md."),
    "find_needle": (find_needle_setup, find_needle_check, "Exactly one YAML config under configs/ has legacy_auth enabled (true). Write its path relative to this directory (e.g. configs/x/y.yaml) to answer.txt."),
    "multi_fix": (multi_fix_setup, multi_fix_check, "`python3 run_tests.py` fails. Fix the code in shop/ so it passes. Do not edit run_tests.py."),
}
