# Agent guide

This repository is an aiogram template for private Telegram menus, localized user flows, registration, and optional moderation. Use Python 3.11 or later. Run commands from the project root with the project virtual environment.

## Structure

| Location | Responsibility |
| --- | --- |
| `main.py` | Compose dependencies, check the schema, configure Telegram commands, and run polling |
| `config/` | Read and validate settings, format logs, and redact secrets |
| `handlers/` | Register feature routers and implement Telegram interaction flows |
| `menus/` | Define typed callbacks, render keyboards, and acknowledge or recover edited menus |
| `middlewares/` | Load user and locale once per handled update, enforce access, and log failures and timings |
| `services/` | Apply business rules and localize text, timestamps, numbers, and command descriptions |
| `database/` | Own sessions, models, repositories, and schema migrations |
| `lang/` | Store JSON catalogs with locale metadata |
| `tests/` | Cover dispatcher, localization, logging, and persistence behavior |

## Add a feature

1. Create or extend a router factory in `handlers/` and include it from `handlers/__init__.py`. Keep registration repeatable so each dispatcher owns its routers.
2. Add an action to `menus/callbacks.py` and use `menus/layout.py` to build the keyboard. Reuse callback values already sent to users. Telegram limits callback data to 64 bytes.
3. Put user-facing strings in the catalogs. Keep placeholder names consistent and let the configured default supply missing keys. Use `I18nService.isolate` for names and mixed-direction values in RTL locales.
4. Use the update's injected user context and existing callback response. Mark privileged handlers with the admin flag. Keep private user data in private-chat handlers.
5. Put database statements in a repository. Use one transaction for related writes, use database conflict handling for races, and add a regression test for observable behavior.

### Add a nested menu or language

For a nested menu, give its screen and actions entries in `menus/callbacks.py`. Build the
screen with `menus.page(language, *entries, parent=Action.PARENT)` so Back returns to
the parent. Use `admin_callback` for privileged menu actions. Data Controls shows the
complete pattern.

For a language, copy `lang/en.json` to a Babel-supported locale filename such as `de.json`.
Set the matching `_meta.code`, localized names, flag, and RTL flag. Preserve named placeholders.
The language picker discovers the file automatically. Use Admin → Reload languages to validate
and load it while the bot is running. For new menu copy, use `I18nService.markdown` with paired
asterisks for bold and `I18nService.get` for button text or callback alerts.

## Work with state and storage

- Use FSM state for short-lived input and store durable records in the database. Bind confirmation buttons to a specific draft ID.
- Never change a deployed migration. Create a new one with `python -m database.migrate revision --message "describe the change"`. Check both a fresh install and an upgrade.
- Keep queries bounded. Use SQL aggregation, request-scoped reads, and throttled activity writes. Exercise PostgreSQL-specific migrations against a disposable PostgreSQL database before release.
- Keep bot tokens, database passwords, and feedback bodies out of log records. Use a module logger and `extra={"fields": {...}}` for identifiers and timings that operators need.

## Verify changes

Run `python -m ruff check .`, `python -m ruff format --check .`, and `python -m pytest`. Use the transport stub and temporary database for automated tests. Start the live polling process only when the task calls for it.
