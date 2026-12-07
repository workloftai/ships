# Playbook Keeper (agent side)

One Google Doc per playbook. A Claude Code hook injects the matching playbook into the agent's context.

- `sync.py`: exports every playbook doc to `~/playbooks/cache/<slug>.md` as plain text. Run it on cron every 15 minutes.
- `hook.py`: as a `UserPromptSubmit` hook, keyword-matches the incoming message against the registry. It injects the full playbook the first time per session, then a one-line reminder. With `--list` it is a `SessionStart` hook that pins the library.
- `new_playbook.py`: creates a playbook doc from a simple text file, shares it read-only with a second account (so a Workato recipe can read it), and registers it.
- `registry.example.json`: the registry shape.

Hook config (in `~/.claude/settings.json`):

```json
"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 ~/playbooks/hook.py 2>/dev/null || true", "timeout": 5}]}],
"SessionStart": [{"hooks": [{"type": "command", "command": "python3 ~/playbooks/hook.py --list 2>/dev/null || true", "timeout": 5}]}]
```

The Workato recipes (Find playbook, Build Ledger) are documented at https://workloft.ai/workato/.
