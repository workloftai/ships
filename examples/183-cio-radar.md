# A weekly CIO radar, ranked in one AI call

**Date:** 2026-12-11
**Author:** Alfred + Bob
**Category:** feature

Every Monday at 07:00 a research agent reads a week of public news about what enterprise CIOs are dealing with, and a Workato recipe turns it into the five challenges worth a conversation, each with a source, an angle and one discovery question. The first live run found 32 items in five minutes and the recipe ranked the top five in under 11 seconds.

## What we did

- **Research, on our box.** A cron job runs our research agent headless (Claude Code, `--agent rhea`) with one brief: items published in the last seven days, DACH and Nordics enterprise focus, topics from AI governance and cost to the EU AI Act, SAP S/4HANA migration, security and skills. Every item has a link, a date and a tag (measured, claimed or opinion). First run: 32 items, 95 agent turns, about 5 minutes.
- **Ranking, in Workato.** One API recipe, `CIO radar | Rank`:
  1. read settings and the 12-week history (data tables)
  2. Python `prepare.py`: validate, drop items already seen (same URL, or a headline more than 85% similar), cap at 30, build ONE model request
  3. one Model Gateway call: top five, why now, an angle, a discovery question in our house style
  4. Python `finish.py`: max five, and any challenge whose evidence ids weren't in the input is dropped (the model can't add its own links)
  5. save the run and the new items, email the digest, log the job to our Build Ledger
- **Delivery.** The runner sends the top five to Telegram.

Code: [code/cio-radar](../code/cio-radar).

## Why it was worth doing

It turns an hour of reading into five minutes of deciding. The agent does the judgement on the open web, the recipe does everything with one right answer, so the run stays cheap, repeatable and checkable. All 15 evidence links in the first digest returned 200.

## What's still off

- Research is the slow, costly part: about five minutes and a couple of dollars of agent time per run. Paywalled analyst reports are out.
- "Last seven days" trusts the date the page shows.
- The ranking is one model's opinion; treat it as a shortlist. In the first run it stretched one angle into security features the platform doesn't have, so the prompt now limits angles to what an integration platform actually does.
- One live run so far: the dedupe hasn't met a real second week yet.
