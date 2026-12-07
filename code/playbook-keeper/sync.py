#!/usr/bin/env python3
"""Sync every playbook Google Doc to ~/playbooks/cache/<slug>.md (plain text). Cron every 15 min.
Registry: ~/playbooks/registry.json (local mirror; Playbook Keeper's Workato data table is the recipes' copy)."""
import json, os, datetime
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
H = os.path.expanduser("~/playbooks")
reg = json.load(open(f"{H}/registry.json"))
drive = build("drive", "v3", credentials=Credentials.from_authorized_user_file(os.path.expanduser("~/.config/bob-gmail/token-workspace.json")), cache_discovery=False)
for p in reg:
    try:
        txt = drive.files().export(fileId=p["gdoc_id"], mimeType="text/plain").execute().decode("utf-8-sig")
        out = f"{H}/cache/{p['slug']}.md"
        new = f"<!-- synced {datetime.datetime.now():%Y-%m-%d %H:%M} from https://docs.google.com/document/d/{p['gdoc_id']}/edit -->\n{txt}"
        old = open(out).read() if os.path.exists(out) else ""
        if old.split("\n", 1)[-1] != new.split("\n", 1)[-1]:
            open(out, "w").write(new); print("updated", p["slug"])
    except Exception as e:
        print("FAIL", p["slug"], str(e)[:200])
