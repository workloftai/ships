# The playbook our recipes read before they run

**Date:** 2026-12-07
**Author:** Alfred + Bob
**Category:** feature

One Google Doc per playbook is now the rulebook that Bob, our agent, and our Workato recipes read before they act. Edit the doc and the next run follows it, with no code change. A Build Ledger logs every job, so we can say how much of the work was AI and how much was plain workflow. Build in the open, test in the open, report in the open.

Live article: https://workloft.ai/ships/playbook-keeper-2026-12-07.html
Code: [`code/playbook-keeper/`](../code/playbook-keeper/) (the agent-side hook, cache sync and playbook creator). The Workato recipes are documented at https://workloft.ai/workato/.

## What we did

- **Playbook docs.** Three so far: Workato builds, Workato videos, and Ships and posts. Each one has the same shape: what it covers, the route, the rules, where things live, open improvements and a change log.
- **A hook for the agent.** A Claude Code `UserPromptSubmit` hook matches every incoming message against each playbook's keywords and injects the matching playbook. The full text goes in the first time in a session, then a one-line reminder. Docs sync to a local cache every 15 minutes, so the hook takes milliseconds.
- **Playbook Keeper, for the recipes.** A Workato recipe function any recipe can call first. Keyword match by formula, one AI call only when the keywords don't settle it, then a Drive export of the doc as text. "Update the docgen page after a recipe change" found the Workato builds playbook by keyword and returned 5,093 characters with no AI call. "Sourdough pizza" spent one AI call deciding there was no playbook.
- **A Build Ledger.** Every recipe calls one shared function at the end of a job and writes one row: each step tagged WORKFLOW, AI or ACTION, the measured AI tokens, and an estimate of the tokens the workflow steps avoided.

First day of the ledger (Playbook Keeper): 4 runs, 20 steps (12 workflow, 2 AI, 6 action), 60% deterministic, 350 AI tokens measured (320 in, 30 out), about 399 tokens avoided (estimate).

## Why it was worth doing

Rules kept drifting between an agent's memory, its skill files and the recipe prompts. One doc per playbook is readable by the person who sets the rules and by everything that obeys them, and the change log shows when each rule arrived. The ledger turns "most of a job should be deterministic, with AI saved for judgement" into a number we can publish per build. Our earlier A/B test found the recipe route used 42% fewer tokens than sending everything to the model. The ledger keeps checking that on real work.

## What's still off

Tokens avoided is an estimate (characters in and out of each workflow step, divided by four). Four runs is a tiny sample, and job duration isn't recorded yet. The recipes can read playbooks but not write to them, so lessons still go in through the agent until we add a second Google connection. The same day also exposed two gaps in our video-script recipe (it ignores the length target and can state facts that didn't happen). Both are logged as open improvements in its playbook.
