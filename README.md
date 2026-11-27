# Telegram bot template

An async aiogram bot with private inline menus, user registration, English and Persian catalogs, feedback, and optional admin tools. SQLite is the default. PostgreSQL is supported through asyncpg.

## Run locally

Use Python 3.11 or later and create a virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `BOT_TOKEN` in `.env`, then apply migrations and start polling.

```powershell
.\.venv\Scripts\python.exe -m database.migrate
.\.venv\Scripts\python.exe main.py
```

On macOS or Linux, use `.venv/bin/python` and `cp .env.example .env`. Open the bot's private Telegram chat and send `/start`. Run a single polling process per bot token. Switch off an existing webhook before starting this polling entry point.

## Bot behavior

- The main menu opens Profile, Settings, Help, and About.
- First-time users choose their language before registration. Telegram?s locale controls the initial prompt when supported. Returning users keep their saved choice. Settings shows the locale and configured display timezone. Profile times are stored in UTC and displayed in the selected locale and display timezone.
- Help opens a feedback workflow with draft, review, back, cancel, and submit. Confirmed feedback is stored once even when a submit is retried. In-progress forms are held in memory and expire when the process restarts.
- Set `ADMIN_IDS` to a comma-separated list of Telegram user IDs to expose `/admin` and the Admin button to those users. The admin screen shows registration counts by language. Moderation restricts bot access for a registered user and can be reversed from the same menu.

## Configuration

Environment variables override `.env`. Relative database, catalog, and log paths resolve from the project root.

| Setting | Default | Purpose |
| --- | --- | --- |
| `BOT_TOKEN` | Required | BotFather token |
| `DATABASE_URL` | `sqlite+aiosqlite:///bot.db` | SQLite file or `postgresql+asyncpg://…` connection |
| `LANG_DIR` | `lang` | Translation catalog directory |
| `TIMEZONE` | `UTC` | IANA timezone name, for example `Asia/Tehran` or `Europe/Berlin` |
| `BOT_COMMANDS` | `start,help,profile,settings,language,cancel` | Comma-separated commands published to Telegram on startup |
| `ADMIN_IDS` | Empty | Optional Telegram ID allowlist |
| `LOG_LEVEL` | `INFO` | Minimum log level |
| `LOG_FORMAT` | `text` | Set to `json` for structured log ingestion |
| `LOG_FILE` | Empty | Optional rotating log file, 5 MB per file with three backups |
| `MAX_CONCURRENT_UPDATES` | `32` | Limit on concurrent polling tasks |
| `SLOW_UPDATE_MS` | `1000` | Threshold for slow-update warnings |
| `ACTIVITY_INTERVAL_SECONDS` | `300` | Minimum interval between routine last-active writes |

## Logs and database

`TIMEZONE` accepts IANA names such as `UTC`, `Asia/Tehran`, and `America/New_York`.
Use a named zone for historical and daylight-saving rules. Display dates change with this
setting. Stored timestamps and export columns ending in `_utc` remain in UTC.

Set `BOT_COMMANDS=start,help,profile,language` to choose the items and order in Telegram's
private command menu. A leading slash is optional and an empty value clears the menu.
The setting controls discovery. Handler permissions and manually typed commands still apply.

### Admin tools

In the bot’s private chat, reply to the message you want to send with `/broadcast`
for all registered, unblocked users or `/broadcast 123,456` for specific users.
The bot copies the replied-to message without the original sender attribution.
Message text and captions are preserved. Broadcasts run one at a time in the
background, with up to six concurrent API requests paced at 25 send attempts
per second. A Telegram flood-control response pauses new broadcast sends across
all workers. The bot reports delivery counts when finished. Stopping the bot
interrupts the active broadcast. Add `broadcast` to `BOT_COMMANDS` if you want it
listed in Telegram’s private command menu.

- **Ping** shows how long it takes this process to resolve and open a TCP connection to
  `api.telegram.org:443`, with a two-second timeout.
- **Reload languages** validates the JSON catalogs and replaces the live translations together.
  A failed load keeps the previous catalogs active. Command descriptions are published at startup.
- **Registration alerts** are opt-in per admin and persist across restarts. They include
  the new user's ID, full Telegram display name, username when present, and localized join time.
- **Data Controls** sends exports in the requesting admin's private chat. SQLite export uses an
  online snapshot. PostgreSQL export requires a compatible `pg_dump` on `PATH` and produces
  a `.dump` archive. CSV and XLSX contain stored user records. Import the CSV's ID column as
  text in Excel to retain every digit.

Logs go to stderr and optionally to the configured rotating file. Update logs include the Telegram update ID and duration. Moderation logs include operator and target IDs for auditing. Tokens, database passwords, and SQL bound values are hidden. Use `LOG_LEVEL=DEBUG` to see individual update timings.

Run `python -m database.migrate current` to inspect the revision. Run `python -m database.migrate` before deploying schema changes. The initial migration recognizes the original unversioned `users` table, preserves its rows, and adds feedback storage. Back up the database before upgrading. The bot checks the revision at startup.

SQLite enables foreign keys and WAL. Keep it on a local disk and use a single polling process. Use PostgreSQL when you need a remotely managed database. The database URL chooses a backend, while Alembic versions the schema within that backend. To move data between SQLite and PostgreSQL, migrate an empty destination and import the data separately.

## Development

```console
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest
```

The tests feed Telegram updates through the dispatcher with a local transport stub and use temporary SQLite databases. Set `TEST_POSTGRES_URL` to a dedicated empty PostgreSQL database to run the optional backend integration test. See [AGENT.md](AGENT.md) for extension and maintenance guidance.
