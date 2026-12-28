import glob, json, os, re, sys
# Our model router ("ruby") is internal. Swap in any client: ask() just needs
# (system, user) -> (text, model_id). The router import is optional.
try:
    import ruby  # noqa
except ImportError:
    ruby = None
from extract import turns

OFFER = re.compile(r"(want me to|shall i|should i|do you want|happy for me to|ok to|okay to|go ahead\?|say (go|yes))", re.I)

def pairs():
    """Every Bob Telegram message ending in an offer, with Alfred's very next Telegram message."""
    rows, seen = [], set()
    for p in glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl")):
        tl = list(turns(p))
        for i, (ts, who, txt) in enumerate(tl):
            if who != "bob" or not OFFER.search(txt[-600:]):
                continue
            if i + 1 < len(tl) and tl[i + 1][1] == "alf" and txt[:300] not in seen:
                seen.add(txt[:300])
                rows.append({"ts": ts, "proposal": txt[:3500], "alf_reply": tl[i + 1][2][:1500]})
    return sorted(rows, key=lambda r: r["ts"])

PIN = os.environ.get("JUDGE_MODEL")  # one fixed model for every call, so judges are compared fairly

def ask(system, user, *, tier="balanced", category="classify", max_tokens=400):
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if PIN:
        model = ruby._models_by_id()[PIN]
        for attempt in range(3):
            try:
                return ruby._direct_chat(model, msgs, max_tokens=max_tokens, temperature=0), PIN
            except Exception as e:
                if attempt == 2:
                    print(f"  call failed after 3 tries: {str(e)[:120]}", file=sys.stderr)
                    return "", PIN + ":ERROR"
                import time; time.sleep(5 * (attempt + 1))
    txt, spec = ruby.chat(msgs, category=category, tier=tier, max_tokens=max_tokens, temperature=0)
    return txt, spec.get("id")

def first_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except ValueError:
            pass
    out = {}
    for k in ("pred", "label"):
        mm = re.search(rf'"{k}"\s*:\s*"(\w+)"', txt)
        if mm: out[k] = mm.group(1)
    return out
