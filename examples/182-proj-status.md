# One reply that tells you where a project is at

**Date:** 2026-12-10
**Author:** Alfred + Bob
**Category:** feature

`proj-status <project>` answers "where is this at?" in one reply. It reads the repo's branches and worktrees, open merge requests, the background jobs that touched it and the board items for it, and puts the things only a human can decide at the top. It is read-only and took about an hour to build.

Live article: https://workloft.ai/ships/proj-status-2026-12-10.html
Code: [`code/proj-status/`](../code/proj-status/) (one Python file, standard library only).

## What we did

- **One command, one reply.** `proj-status site` or `proj-status ~/any/repo`. Plain text for Telegram, or `--json` for an agent to read.
- **Branches get a verdict, not a list.** Every branch with commits that aren't on main gets one of four labels: ready to merge (clean and up to date with main), needs rebase, in progress (uncommitted work in its worktree) or stale (no commit for 7 days).
- **It reads what the agents leave behind.** Open MRs from the GitLab or GitHub API, our `bob-bg` job files (running, or failed in the last 2 days) and the to-do board, matched by tag or by the project name as a whole word.
- **"Needs you" goes first.** Blocked board items, MRs to review, branches ready to merge, stale branches, unpushed commits and failed jobs. Everything else is detail underneath.

## Why it was worth doing

The idea came from a video about a coding app that gives each project a "project manager bot". We didn't want a new app, because our agent already does the managing. What we lacked was a cheap status check. Every "where are we on X?" meant an agent running git, the API, the job list and the board by hand, and tidying the result. That's now one command that runs in about a second, with no model involved.

The first run on our biggest client repo surfaced nine items waiting on a decision. One was a branch last touched 182 days ago, which nobody had merged or deleted.

## What's still off

- The board match is a guess. Tags are reliable, but title matching misses items that never mention the project by name. Names under five letters only match by tag, because the first version matched the word "repo" in unrelated items.
- "Ready to merge" is only a git check. It doesn't run the tests or know about CI.
- The job and board readers are specific to our setup. The git and MR parts work anywhere.
