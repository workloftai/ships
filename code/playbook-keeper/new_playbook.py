#!/usr/bin/env python3
"""Create a playbook Google Doc from a simple text file, share it read-only with Alf's Workato Google, register it.
Text format: first line = title; lines starting '# ' = HEADING_1; '> ' = grey italic note; 'Key: value' lines with a short key get a bold key; rest normal.
Usage: new_playbook.py <slug> <file.txt> "<comma,keywords>"
Registers in ~/playbooks/registry.json and Playbook Keeper's data table (~/workato/playbook-keeper/registry.json + seed.py)."""
import json, os, re, sys, subprocess, datetime
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
slug, src, kw = sys.argv[1], sys.argv[2], [k.strip() for k in sys.argv[3].split(",") if k.strip()]
cred = Credentials.from_authorized_user_file(os.path.expanduser("~/.config/bob-gmail/token-workspace.json"))
docs = build("docs", "v1", credentials=cred, cache_discovery=False)
drive = build("drive", "v3", credentials=cred, cache_discovery=False)
lines = open(src).read().rstrip("\n").split("\n")
title = lines[0].strip()
text, styles = "", []
for i, l in enumerate(lines):
    kind = "TITLE" if i == 0 else "N"
    if i and l.startswith("# "): l, kind = l[2:], "HEADING_1"
    elif l.startswith("> "): l, kind = l[2:], "ITAL"
    st = len(text) + 1; text += l + "\n"
    if kind != "N": styles.append((kind, st, st + len(l)))
    m = re.match(r"^([A-Z][A-Za-z /&'-]{1,28}):\s", l)
    if kind == "N" and m: styles.append(("BOLD", st, st + len(m.group(1)) + 1))
did = docs.documents().create(body={"title": title}).execute()["documentId"]
reqs = [{"insertText": {"location": {"index": 1}, "text": text}}]
for kind, a, b in styles:
    if kind in ("TITLE", "HEADING_1"):
        reqs.append({"updateParagraphStyle": {"range": {"startIndex": a, "endIndex": b}, "paragraphStyle": {"namedStyleType": kind}, "fields": "namedStyleType"}})
    elif kind == "BOLD":
        reqs.append({"updateTextStyle": {"range": {"startIndex": a, "endIndex": b}, "textStyle": {"bold": True}, "fields": "bold"}})
    elif kind == "ITAL":
        reqs.append({"updateTextStyle": {"range": {"startIndex": a, "endIndex": b}, "textStyle": {"italic": True, "foregroundColor": {"color": {"rgbColor": {"red": .45, "green": .45, "blue": .45}}}}, "fields": "italic,foregroundColor"}})
docs.documents().batchUpdate(documentId=did, body={"requests": reqs}).execute()
drive.permissions().create(fileId=did, body={"type": "user", "role": "reader", "emailAddress": "READER_EMAIL@example.com"}, sendNotificationEmail=False).execute()
name = title.replace("Playbook: ", "")
R = os.path.expanduser("~/playbooks/registry.json"); reg = json.load(open(R))
reg = [p for p in reg if p["slug"] != slug] + [{"name": name, "slug": slug, "gdoc_id": did, "keywords": kw}]
json.dump(reg, open(R, "w"), indent=1)
PK = os.path.expanduser("~/workato/playbook-keeper/registry.json")
if os.path.exists(PK):
    pk = json.load(open(PK)); rows = pk if isinstance(pk, list) else pk.get("rows", [])
    rows = [r for r in rows if r.get("name") != name] + [{"name": name, "gdoc_id": did, "keywords": ", ".join(kw), "owner": "Alf",
            "updated_at": datetime.date.today().isoformat(), "active": True}]
    json.dump(rows if isinstance(pk, list) else {**pk, "rows": rows}, open(PK, "w"), indent=1)
    print(subprocess.run(["python3", "seed.py"], cwd=os.path.dirname(PK), capture_output=True, text=True).stdout[-300:])
print(f"https://docs.google.com/document/d/{did}/edit")
