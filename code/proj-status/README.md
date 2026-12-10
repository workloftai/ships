# proj-status

One reply that tells you where a project is at.

```bash
proj-status site            # a named project (see ALIASES)
proj-status ~/some/repo     # or any git repo path
proj-status site --json     # machine-readable, for an agent to read
```

It is read-only: it never merges, pushes or edits anything. For one repo it pulls together:

- **Unmerged branches and worktrees**, each labelled: ready to merge (clean, up to date with main), needs rebase, in progress (uncommitted work), or stale (no commit for 7 days).
- **The main checkout**: uncommitted files, and whether main is ahead of or behind origin.
- **Open merge requests**: GitLab (needs `GITLAB_TOKEN`) or GitHub (uses `GITHUB_TOKEN` if set).
- **Background jobs** that touched the repo (our `bob-bg` runner keeps one JSON file per job).
- **Board items** for the project (our to-do board is Supabase-backed; blocked means waiting on a human).

It leads with **Needs you**: blocked board items, open MRs, branches ready to merge, stale branches, unpushed commits and failed jobs. Those are the things only a human can decide.

The bob-bg and board readers are specific to our setup. Swap them for whatever your agents write to. The git and MR parts are general.

Example, from a scratch repo with four branches:

```
📍 repo status, Thu 10 Dec 03:55

Needs you (1):
  • Merge feat-export (+1): CSV export for referrals

Repo: /tmp/demo/repo on main
  Working tree: clean
  Unmerged branches (4, 4 worktree(s)):
    feat-export [worktree]: +1, 0h old, ready to merge (clean, up to date with main)
    feat-ready [worktree]: +1, 0h old, needs rebase (1 behind main)
    feat-rebase: +1, 0h old, needs rebase (1 behind main)
    feat-wip [worktree]: +1, 0h old, in progress (uncommitted work)
```

Python 3.10+, standard library only.
