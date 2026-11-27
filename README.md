![A paper plane lifting from a chat bubble on a midnight-blue background](docs/readme-banner.png)

# Telegram Bot Sample

A Python starter project for building your own Telegram bot with [aiogram](https://docs.aiogram.dev/). Start with a working private-chat menu, then add your own screens, languages, and workflows.

[Quick start](#quick-start) · [Bot commands](#bot-commands) · [Admin tools](#admin-tools) · [Configuration](#configuration) · [Customize the bot](#customize-the-bot) · [Troubleshooting](#troubleshooting)

## Quick start

You need **Python 3.11 or later**, a Telegram account, and a copy of this repository. Git is needed only if you use the clone command.

### 1. Create a bot in Telegram

Open [@BotFather](https://t.me/BotFather), send `/newbot`, and follow the prompts. Keep the bot username so you can find it later. BotFather also gives you a token that lets this project connect to your bot.

> [!IMPORTANT]
> Treat your bot token like a password. Put it in your local `.env` file and keep that file private. If the token is exposed, revoke it and issue a replacement through BotFather. [Telegram setup guide](https://core.telegram.org/bots/tutorial#obtain-your-bot-token)

### 2. Download the project and install its dependencies

If you already downloaded the project, open a terminal in the folder containing `main.py` and skip the clone commands.

```sh
git clone https://github.com/nimazerobit/telegram-bot-sample.git
cd telegram-bot-sample
```

A **virtual environment** keeps this project's Python packages in its own folder. The commands below use that environment directly, so you can run them without activating it.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

<details>
<summary>macOS or Linux commands</summary>

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

</details>

> [!TIP]
> If you already have a `.env` file, skip the copy step and edit your existing file. On Windows, use `py -3` in place of `python` to create the virtual environment if only the Python launcher is available.

### 3. Configure, create the database, and start

Open `.env` in a text editor and replace the placeholder below with your BotFather token. The other settings can stay at their defaults for a first run.

```dotenv
BOT_TOKEN=your_token_from_botfather
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m database.migrate
.\.venv\Scripts\python.exe main.py
```

<details>
<summary>macOS or Linux commands</summary>

```bash
.venv/bin/python -m database.migrate
.venv/bin/python main.py
```

</details>

The migration command creates `bot.db` and the tables the bot needs. The second command starts **long polling**, which means the process keeps asking Telegram for new messages and button taps. Leave the terminal open while you use the bot. Press **Ctrl+C** to stop it.

### 4. Try it in Telegram

Open the bot's private chat by its username and send `/start`. Choose **English** or **Persian** to register. Send `/profile` to view your Telegram ID and use **Copy Telegram ID** if you want to enable admin access. Open **Help** to try the feedback form, or **Settings → Language** to change your language.

## Bot commands

| Command | What it opens or does | Access |
| --- | --- | --- |
| `/start` | Choose a language on first use or open the main menu | Anyone |
| `/help` | Show help and open the feedback form | Anyone can view help |
| `/profile` | View and copy your Telegram ID, and see join and activity dates | Registered users |
| `/settings` | View language and display timezone preferences | Registered users |
| `/language` | Change your saved language | Registered users |
| `/cancel` | Leave the current form | Registered users |
| `/admin` | Open registration statistics and admin tools | Configured admins |
| `/broadcast` | Copy a replied-to message to eligible users | Configured admins |

Returning users keep their saved language. Before registration, the bot uses the Telegram locale when supported and English as a fallback. Profile dates follow `TIMEZONE`. The bot stores timestamps in UTC.

The feedback form lets you review, go back, cancel, or submit. Submitted feedback is saved in the database. Drafts are held in memory and are cleared when the bot stops.

## Admin tools

Register with `/start`, copy your ID using `/profile`, and add it to `ADMIN_IDS` in `.env`. For multiple admins, separate IDs with commas. Use Telegram's numeric IDs here.

```dotenv
ADMIN_IDS=123456789,987654321
```

Restart the bot and send `/admin` or tap **Admin** from the main menu.

| Tool | What it does |
| --- | --- |
| **Statistics** | Shows total registrations and counts by language |
| **Block / Unblock** | Changes access for a registered user by Telegram ID |
| **Ping** | Times DNS resolution and the TCP connection to `api.telegram.org:443`, with a two-second timeout, and shows the result in an alert |
| **Reload languages** | Validates translation files and swaps the active catalogs. If validation fails, the current translations stay active |
| **Registration alerts** | Tap the 🔴 or 🟢 button to toggle notifications for your admin account. The setting survives restarts. Alerts include the user's ID, full name, username when available, and localized join time |
| **Data Controls** | Sends a database snapshot or a CSV or XLSX export to your private admin chat |

### Send an announcement

Reply to the message you want to copy in the bot's private chat and send one of these commands.

| Command in your reply | Recipients |
| --- | --- |
| `/broadcast` | All registered, unblocked users |
| `/broadcast 123456789,987654321` | The listed IDs that are registered and unblocked, up to 500 IDs |

The bot copies the text or media without Telegram's original sender attribution. Content inside the message, including captions, is preserved. Only one broadcast runs at a time. It runs in the background, uses up to six concurrent requests, and paces attempts at 25 per second. Telegram flood-control responses pause new sends. The bot reports delivery counts when finished.

> [!NOTE]
> Stopping the process interrupts the current broadcast. The job is held in memory.

### Export data

- **Database** creates an online SQLite snapshot or a PostgreSQL `.dump` archive. For PostgreSQL, install a compatible `pg_dump` and make sure it's on your `PATH`.
- **Users CSV** is useful for data import and scripts. In Excel, import the `telegram_id` column as **text** to preserve every digit.
- **Users XLSX** opens directly in Excel. Telegram IDs are written as text. User rows are streamed in batches, and file writing runs separately from the bot's event loop.

> [!WARNING]
> Database and user exports contain private records. Share them only with people authorized to access the data. Exports are subject to the bot's upload limit, and XLSX is also subject to Excel's worksheet row limit.

## Configuration

[.env.example](.env.example) lists the supported settings. Values already set in your system environment take precedence over `.env`. Relative paths for databases, languages, and logs resolve from the project folder.

| Setting | Default | When to change it |
| --- | --- | --- |
| `BOT_TOKEN` | Required | Set the token from BotFather |
| `DATABASE_URL` | `sqlite+aiosqlite:///bot.db` | Choose a different SQLite file or connect to PostgreSQL |
| `LANG_DIR` | `lang` | Load catalogs from another directory |
| `TIMEZONE` | `UTC` | Use an IANA timezone such as `Asia/Tehran`, `Europe/Berlin`, or `America/New_York` for displayed dates |
| `ADMIN_IDS` | Empty | Enable admin access for specific numeric Telegram IDs |
| `BOT_COMMANDS` | `start,help,profile,settings,language,cancel` | Choose which slash commands Telegram lists and in what order |
| `LOG_LEVEL` | `INFO` | Set `DEBUG` to see individual update timings |
| `LOG_FORMAT` | `text` | Set `json` for structured log collection |
| `LOG_FILE` | Empty | Set a file path such as `logs/bot.log` to keep a rotating log |
| `MAX_CONCURRENT_UPDATES` | `32` | Cap the number of polling updates handled concurrently |
| `SLOW_UPDATE_MS` | `1000` | Change the threshold in milliseconds for a slow-update warning |
| `ACTIVITY_INTERVAL_SECONDS` | `300` | Change the minimum interval between routine last-active writes |

For example, `BOT_COMMANDS=start,help,profile,language` changes the Telegram command menu on the next start. A leading slash is optional. Set `BOT_COMMANDS=` to clear the list. The list controls what Telegram displays. Typed commands still follow the bot's access rules.

### Database and upgrades

SQLite is ready to use locally. It enables foreign keys and write-ahead logging. Keep its file on a local disk. For a PostgreSQL deployment, set a URL such as `postgresql+asyncpg://bot_user:password@localhost:5432/bot_db` and run the same migration command against that database.

The examples below use `python` from an active virtual environment. You can also use the full virtual-environment Python path from the quick start.

```sh
python -m database.migrate current
python -m database.migrate
```

> [!IMPORTANT]
> Back up your existing database before applying schema changes. Run migrations before starting an updated version of the bot. To switch from SQLite to PostgreSQL, migrate the destination and transfer the data separately.

### Logs

Logs go to the terminal through stderr. Setting `LOG_FILE` also writes a rotating file with a 5 MB threshold and three backups. Update logs include the Telegram update ID and elapsed time when logged. Moderation entries record the admin and target IDs. The logging configuration redacts configured secrets.

## Customize the bot

| Location | Start here when you want to… |
| --- | --- |
| [`handlers/`](handlers/) | Add a command, screen, or conversation flow |
| [`menus/`](menus/) | Define callback actions, buttons, and Back navigation |
| [`lang/`](lang/) | Change displayed text or add a language |
| [`services/`](services/) | Change behavior such as broadcasts, exports, or localization |
| [`database/`](database/) | Change stored data, queries, or migrations |
| [`config/`](config/) | Add settings or change logging |
| [`middlewares/`](middlewares/) | Change per-update access, context, state handling, or logging |
| [`main.py`](main.py) | See how the pieces fit together and how polling starts |
| [`tests/`](tests/) | See examples of bot flows exercised without Telegram |

### Add a menu

Define an action in [`menus/callbacks.py`](menus/callbacks.py), register a handler in [`handlers/`](handlers/), and add localized labels. Use `menus.page(language, *entries, parent=Action.PARENT)` to build a nested menu with a Back button. Data Controls is a working example. See [AGENT.md](AGENT.md) for extension patterns.

### Add a language

Copy [`lang/en.json`](lang/en.json) to a Babel-supported locale file such as `lang/de.json`. Update the `_meta` fields, including the locale code, display name, native name, flag, and right-to-left setting. Translate the messages while keeping placeholders such as `{first_name}` intact. Start the bot or use **Admin → Reload languages**. The picker discovers valid catalogs automatically.

## Troubleshooting

| If you see… | Check… |
| --- | --- |
| `python` is unavailable | Install Python 3.11 or later, reopen your terminal, and check `python --version` or `python3 --version` |
| `BOT_TOKEN is required` or Telegram rejects the token | Check that the project root contains `.env` and its token belongs to the bot you opened |
| A schema revision error | Run `python -m database.migrate` with the same configuration used to start the bot |
| A polling conflict or active webhook error | Stop any other polling process using the token. Remove a webhook through the deployment that set it up if you're switching this bot to polling |
| The Admin button is missing | Register first, confirm your numeric ID is in `ADMIN_IDS`, restart the process, then send `/start` |
| Changes to languages are missing | Check the locale code, filename, and placeholders, then use **Reload languages** and review the logs |
| A PostgreSQL database export fails | Check that `pg_dump` is installed, compatible with the server, and available on the bot process's `PATH` |

## Run the checks

Run the commands below from the repository root. Use the virtual-environment Python path from the quick start in place of `python` if your environment is inactive.

```sh
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m pytest
```

The tests use temporary SQLite databases and a simulated Telegram transport. Set `TEST_POSTGRES_URL` to a dedicated empty PostgreSQL database to include the optional PostgreSQL integration test.
