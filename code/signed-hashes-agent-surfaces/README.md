# Signed hashes for every hook, MCP entry and git hook

`agent-surface-integrity.py` keeps a per-surface sha256 plus a private text snapshot of every place an agent or
git can be told to run something:

- hook commands in `~/.claude/settings*.json` and each repo's `.claude/settings*.json`, plus the scripts they call
  (absolute, `~`, `$CLAUDE_PROJECT_DIR` or repo-relative paths)
- MCP server entries in `~/.claude.json` (global and per project) and every `.mcp.json`
  (type, url, command, args; env and header VALUES are never read into the baseline)
- git hooks (`.git/hooks/*` minus samples) and `core.hooksPath`
- user-level systemd units and macOS LaunchAgents

On a change it checks only the ADDED lines for remote fetch, pipe-to-shell or credential reads. A new git hook,
new project-level hook, new user service, changed hooksPath or a baseline whose HMAC no longer verifies always
alerts (exit 1). Everything else is adopted and journalled.

```
python3 agent-surface-integrity.py --approve     # sign the current state
python3 agent-surface-integrity.py               # nightly: exit 1 on HIGH
python3 agent-surface-integrity.py --home /tmp/x # run against a fixture home
python3 asi_canary.py                            # 10 inert canaries + 7 benign edits
```

Our numbers: 0/10 canaries caught by our previous scanner, 10/10 by this one, 0 alarms on 7 benign edits,
109 surfaces hashed on our server in 0.2 s. The canaries are text only, point at `.invalid` hosts and never run.

Limits: anything running as your user can read the HMAC key and re-sign, so treat the signature as a tripwire.
On-disk only. On a suspected token leak, inspect the machine before you revoke (Mini Shai-Hulud style worms can
wipe the home folder when their stolen token stops working).
