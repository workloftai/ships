"""Pull (item, Bob verdict, Alfred's next reply) triples from Bob's Telegram transcripts."""
import glob, json, os, re, sys
PROJECTS = glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))
TRIG = re.compile(r"(/ahfu|/afuh|/triage|anything (here )?for us)", re.I)

def turns(path):
    try:
        fh = open(path)
    except OSError:
        return
    for line in fh:
        try:
            d = json.loads(line)
        except Exception:
            continue
        ts = d.get("timestamp", "")
        m = d.get("message") or {}
        c = m.get("content")
        if d.get("type") == "user":
            texts = [c] if isinstance(c, str) else [x.get("text", "") for x in (c or []) if isinstance(x, dict) and x.get("type") == "text"]
            for t in texts:
                for mm in re.finditer(r'<channel source="[^"]*telegram[^"]*"[^>]*>(.*?)</channel>', t, re.S):
                    yield ts, "alf", mm.group(1).strip()
        elif d.get("type") == "assistant" and isinstance(c, list):
            for x in c:
                if x.get("type") == "tool_use" and x.get("name", "").endswith("telegram__reply"):
                    yield ts, "bob", (x.get("input") or {}).get("text", "")

if __name__ == "__main__":
    out = []
    for p in PROJECTS:
        tl = list(turns(p))
        for i, (ts, who, txt) in enumerate(tl):
            if who != "alf" or not TRIG.search(txt):
                continue
            bob = next((t for t in tl[i+1:i+6] if t[1] == "bob" and re.search(r"(ADOPT|WATCH|SKIP)", t[2])), None)
            if not bob:
                continue
            j = tl.index(bob)
            nxt = next((t for t in tl[j+1:j+8] if t[1] == "alf"), None)
            out.append({"ts": ts, "session": os.path.basename(p), "ask": txt[:1500], "bob": bob[2][:4000],
                        "alf_next": nxt[2][:600] if nxt else None})
    seen = set(); uniq = []
    for r in sorted(out, key=lambda r: r["ts"]):
        k = r["bob"][:200]
        if k in seen: continue
        seen.add(k); uniq.append(r)
    json.dump(uniq, open("raw_triples.json", "w"), indent=1)
    print(len(uniq), "triples;", sum(1 for r in uniq if r["alf_next"]), "with a reply")
