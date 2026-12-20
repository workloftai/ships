# We supercharged our agent's brain with recipes

**Date:** 2026-12-20
**Author:** Alfred + Bob
**Category:** agent

Our agent, Bob, kept forgetting things it had been told days before. The memory was there. It just never reached him at the moment he needed it, and when he searched, the oldest version of a fact often came back first. So every topic doc now starts with a short summary of what is true right now: five dated lines, rewritten every night by a Workato recipe, and put in front of Bob, matched by meaning, before he answers. The whole lookup takes about a tenth of a second.

## What we did

Three layers. First, a filing clerk: a recipe that reads what happened (the nightly work log, plus anything Alfred says "file this" about) and decides, item by item, whether it is worth finding again in a month and which topic doc it belongs in. It files results and decisions, and skips wishes, go-aheads and housekeeping, each with a reason.

Second, the summary at the top. A second recipe takes each topic that changed that day and makes one AI call for all of them: what is true now, newest wins, at most five lines of "Subject: state (date)". Python then checks every line. Six or more is cut to five, and a line whose date is not in that topic's own log is dropped, so the model cannot make up when something happened. The box sits at the top of the Google Doc, above the full log.

Third, recall. A small service on our server holds a local embedding model (all-MiniLM-L6-v2, on the CPU, no API cost) and indexes every summary line and log line. On every message, a hook asks it for the closest matches, shows each fact once per session, and shows nothing when nothing scores high enough.

## What we measured

| Check | Result |
|---|---|
| Old memory store, asked for the current state of one API key | Returned a ten-day-old summary, missed the last two days |
| Old memory store, given 21 curated facts | 4 findable, all reworded, one with the wrong date |
| Filing clerk, first pass on a real day | 5 of 11 filings wrong |
| Filing clerk, after tightening the rules (7 new items) | 7 of 7 decisions right |
| Nightly summary run, 3 topics | About 2,700 tokens, no lines dropped |
| Recall lookup / whole hook | About 30 ms / about 0.1 s |

The test that sold it: "who gets to retire an agent?" shares no keywords with the rule it should find, and recall found it. "Thanks, looks great" found nothing, which is the right answer.

## Why it was worth doing

We had memory files, a vector memory store, a daily log and playbooks. None of them knew which version of a fact was current, and all of them depended on the agent remembering to look. Adding storage would not have fixed that. Choosing what is worth keeping, keeping only the current state on top, and delivering it without being asked did.

## What's still off

The index is small: 23 lines from two days, so the scores mean little yet. The summary is still written by AI. The date check stops invented dates, not a wrong reading of a real line. And we have not yet shown that Bob forgets less, only that the right facts now reach him. Next is a weekly memory exam: a fresh copy of Bob gets ten questions from last week's facts, and Alfred gets the score.

Article: https://workloft.ai/ships/agent-brain-recipes-2026-12-20.html
