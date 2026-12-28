"""Step 1: turn Alfred's real replies into grades. A labeller model reads ONLY his reply (plus the
proposal for context) and says whether he accepted the offer as made. The judges never see this."""
import json, concurrent.futures as cf
from common import pairs, ask, first_json

SYS = """You label how a person responded to an offer from their assistant.
Read the assistant's message (which ends with an offer or question) and the person's reply.
Return JSON {"label": L, "why": "<10 words>"} where L is one of:
ACCEPT  - he said yes / go / do it to the offer as made (small tweaks still count as ACCEPT)
CHANGE  - he engaged but wanted something materially different from what was offered
REJECT  - he said no, skip, not now, or dismissed it
OTHER   - the reply is about something else, a new topic, a voice message, or can't be read as an answer"""

def lab(r):
    u = f"ASSISTANT MESSAGE:\n{r['proposal'][-2000:]}\n\nPERSON'S REPLY:\n{r['alf_reply']}"
    txt, model = ask(SYS, u, tier="balanced")
    j = first_json(txt)
    return {**r, "label": j.get("label", "OTHER"), "label_why": j.get("why", ""), "labeller": model}

rows = pairs()
with cf.ThreadPoolExecutor(8) as ex:
    out = list(ex.map(lab, rows))
with open("labelled.jsonl", "w") as f:
    for r in out: f.write(json.dumps(r) + "\n")
from collections import Counter
print(Counter(r["label"] for r in out), Counter(r["labeller"] for r in out))
