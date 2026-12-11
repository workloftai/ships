# CIO radar

A weekly research agent plus a Workato recipe that turns a week of public news into the five CIO challenges worth a conversation.

- `cio_radar.py`: runs a research agent headless (Claude Code, `--agent rhea`) to collect 20 to 35 public items from the last 7 days, posts them to the recipe, sends the top 5 to Telegram.
- `prepare.py` (recipe step 3, Python): validates, drops anything seen in the last 12 weeks (exact URL or near-identical title), caps the list, builds the one model request.
- `finish.py` (recipe step 5, Python): keeps at most 5, throws out any item whose evidence wasn't in the input (no invented links), builds the digest and the rows to save.

The recipe itself: API trigger, read settings and history (data tables), prepare, one Model Gateway call, finish, save run and history, email the digest, log to a build ledger. Prompts and limits live in a settings table, not in the steps.

Environment: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `CIO_RADAR_API`, `DISCOVERY_FILE`, and an `.api_key` file for the API Platform token.
