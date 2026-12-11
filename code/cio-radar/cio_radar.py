#!/usr/bin/env python3
"""CIO radar, Bob's side (11 Dec 2026). Weekly (cron Mon 07:00 UK):
  1 a headless Rhea researches what's on DACH and Nordics enterprise CIOs' minds in the last 7 days (public sources only) -> findings JSON
  2 POST /cio-radar-v1/rank (Workato 'CIO radar | Rank': dedupe vs 12 weeks, ONE AI call ranks the top 5, saves, emails Alf, Build Ledger)
  3 Telegram Alf the top 5
Usage: python3 cio_radar.py run [--dry] [--findings FILE]   (--findings skips the research step, for re-runs)"""
import argparse, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from client import post
ALFRED = os.environ.get("TELEGRAM_CHAT_ID", "")
TOPICS = "AI governance and AI cost, agent sprawl, EU AI Act and sovereignty, SAP S/4HANA migration and ERP modernisation, security, skills and operating model"
PROMPT = """Weekly CIO radar research run ({today}). Public sources only. Find what is on the minds of enterprise CIOs, especially in DACH
(Germany, Austria, Switzerland) and the Nordics, from items PUBLISHED in the last 7 days ({since} to {today}). Topics: {topics}.
Good sources: CIO.com / CIO.de / Computerwoche, Handelsblatt, Heise, ComputerWeekly, Gartner and Forrester press releases, IDC, Bitkom,
EU Commission and national regulators, vendor announcements that change what CIOs must do (SAP, Microsoft, AWS, Google, OpenAI, Anthropic),
big surveys, notable CIO interviews, outages or incidents. Skip listicles, vendor marketing with no news and anything older than 7 days.
Aim for 20 to 35 distinct items. For each: title (your own plain-English headline, max 15 words), url (the primary article, real and opened),
source (publication), date (YYYY-MM-DD, publication date), topic (one of the topics above), summary (max 50 words: what happened and why a CIO
cares; only what the source says), tag (measured | claimed | opinion).
Write ONLY a JSON array of these objects to the file {out} (UTF-8), then reply with one line: the number of items written.
Never invent a URL or a number. If you can't open a page, leave it out."""


def tg(text):
    tok = None
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        return False
    body = urllib.parse.urlencode({"chat_id": ALFRED, "text": text[:3900], "disable_web_page_preview": "true"}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=body, timeout=15)
        return True
    except Exception:
        return False


def research(out_file):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    since = datetime.fromtimestamp(time.time() - 7 * 86400, timezone.utc).strftime("%Y-%m-%d")
    cmd = ["claude", "-p", "--agent", "rhea", "--settings", '{"disableAllHooks": true}', "--no-session-persistence",
           "--allowedTools", "WebSearch WebFetch Read Write", "--max-turns", "120", "--output-format", "json", "--",
           PROMPT.format(today=today, since=since, topics=TOPICS, out=out_file)]
    p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=3600)
    try:
        meta = json.loads(p.stdout)
    except ValueError:
        meta = {"raw": p.stdout[-500:], "stderr": p.stderr[-500:]}
    return meta


def bank():
    t = open(os.environ.get("DISCOVERY_FILE", "discovery-questions.md")).read()
    i = t.find("## Bank")
    return re.sub(r"\n{3,}", "\n\n", t[i:] if i >= 0 else t)[:6000]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--findings")
    a = ap.parse_args()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    d = os.path.join(HERE, "runs", run_id); os.makedirs(d, exist_ok=True)
    ff = a.findings or os.path.join(d, "findings.json")
    if not a.findings:
        meta = research(ff)
        json.dump(meta, open(os.path.join(d, "rhea_meta.json"), "w"), indent=1)
    try:
        findings = json.load(open(ff))
    except Exception as e:
        tg(f"CIO radar {run_id}: research step failed ({type(e).__name__}). Nothing ranked. See {d}")
        pass  # hook your own alerting here
        sys.exit(1)
    r = post("rank", {"run_id": run_id, "mode": "dry" if a.dry else "live", "findings_json": json.dumps(findings), "discovery_bank": bank()}, timeout=60)
    json.dump(r, open(os.path.join(d, "rank.json"), "w"), indent=1)
    if r.get("status") == "no_new":
        tg(f"CIO radar, week of {run_id[:8]}: {r.get('n_in')} items found, all already covered in the last 12 weeks. Nothing new to rank.")
    elif r.get("status") != "done":
        tg(f"CIO radar {run_id}: ranking failed: {r.get('error')}")
        pass  # hook your own alerting here
        sys.exit(1)
    else:
        top = json.loads(r.get("top5_json") or "[]")
        lines = [f"CIO radar, week of {datetime.now(timezone.utc).strftime('%d %b')}: top {len(top)} CIO challenges ({r.get('n_new')} new items)", ""]
        for c in top:
            e = c["evidence"][0]
            lines += [f"{c['rank']}. {c['challenge']}", f"   {c['why_now']}", f"   Ask: \"{c['discovery_question']}\"", f"   {e['source']}: {e['url']}", ""]
        lines.append("Full digest with Workato angles is in your email." + (" (DRY RUN, nothing saved)" if a.dry else ""))
        tg("\n".join(lines))
        pass
    print(r.get("status"), r.get("_secs"), "s", r.get("n_in"), r.get("n_new"), r.get("n_dupes"))


if __name__ == "__main__":
    main()
