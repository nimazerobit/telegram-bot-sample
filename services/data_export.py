"""Admin exports using a consistent snapshot or a streamed query."""

import asyncio
import csv
import os
import sqlite3
from contextlib import aclosing, closing
from pathlib import Path

from sqlalchemy import select
from xlsxwriter import Workbook

from database.db import Database
from database.models import User

HEADERS = (
    "telegram_id",
    "first_name",
    "username",
    "language",
    "joined_at_utc",
    "last_seen_at_utc",
    "is_blocked",
)


def _sqlite_backup(source: Path, target: Path) -> None:
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(target)) as backup:
            original.backup(backup)


async def export_database(database: Database, folder: Path) -> Path:
    url = database.engine.url
    if database.engine.dialect.name == "sqlite":
        if not url.database or url.database == ":memory:":
            raise ValueError("A file-backed SQLite database is required")
        target = folder / "bot.db"
        await asyncio.to_thread(_sqlite_backup, Path(url.database), target)
        return target

    target = folder / "bot.dump"
    env = os.environ.copy()
    env.update(
        {
            key: str(value)
            for key, value in {
                "PGHOST": url.host,
                "PGPORT": url.port,
                "PGUSER": url.username,
                "PGPASSWORD": url.password,
                "PGDATABASE": url.database,
                "PGSSLMODE": url.query.get("sslmode") or url.query.get("ssl"),
            }.items()
            if value is not None
        }
    )
    process = await asyncio.create_subprocess_exec(
        "pg_dump",
        "--no-password",
        "--format=custom",
        "--file",
        str(target),
        env=env,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        if await asyncio.wait_for(process.wait(), 120):
            raise RuntimeError("pg_dump failed")
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    return target


async def _user_rows(database: Database):
    async with database.sessions() as session:
        query = (
            select(
                *(
                    getattr(User, key)
                    for key in (
                        "telegram_id",
                        "first_name",
                        "username",
                        "language",
                        "joined_at",
                        "last_seen_at",
                        "is_blocked",
                    )
                )
            )
            .order_by(User.telegram_id)
            .execution_options(yield_per=500)
        )
        result = await session.stream(query)
        try:
            async for telegram_id, name, username, language, joined, seen, blocked in result:
                yield (
                    str(telegram_id),
                    name,
                    username or "",
                    language,
                    joined.isoformat() + "Z",
                    seen.isoformat() + "Z",
                    str(int(blocked)),
                )
        finally:
            await result.close()


def _csv_cell(value: str) -> str:
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
        else value
    )


async def export_users(database: Database, folder: Path, *, xlsx: bool) -> Path:
    target = folder / ("users.xlsx" if xlsx else "users.csv")
    async with aclosing(_user_rows(database)) as rows:
        if xlsx:
            with Workbook(
                str(target),
                {
                    "constant_memory": True,
                    "tmpdir": str(folder),
                    "strings_to_formulas": False,
                    "strings_to_urls": False,
                },
            ) as workbook:
                sheet = workbook.add_worksheet("Users")
                sheet.freeze_panes(1, 0)
                sheet.set_column(0, 6, 24)
                sheet.write_row(0, 0, HEADERS, workbook.add_format({"bold": True}))
                index = 1
                async for row in rows:
                    if sheet.write_row(index, 0, row) < 0:
                        raise ValueError("User export exceeds the worksheet row limit")
                    index += 1
        else:
            with target.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(HEADERS)
                async for row in rows:
                    writer.writerow(map(_csv_cell, row))
    return target
