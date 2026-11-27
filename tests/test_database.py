import asyncio
import os
import sqlite3
from dataclasses import replace
from datetime import datetime

import pytest
from sqlalchemy import func, inspect, select, update

from database.db import Database
from database.migrate import current, require_current_schema, upgrade
from database.models import Feedback, User
from database.repositories.feedback_repository import FeedbackRepository
from database.repositories.user_repository import UserRepository
from services.user_service import UserService

LARGE_ID = (1 << 51) + 17
LEGACY_SQL = """
CREATE TABLE users (
    telegram_id INTEGER NOT NULL PRIMARY KEY UNIQUE,
    username VARCHAR,
    first_name VARCHAR NOT NULL,
    language VARCHAR,
    joined_at DATETIME NOT NULL,
    last_seen_at DATETIME NOT NULL,
    is_blocked INTEGER NOT NULL
)
"""


async def test_upgrade_an_unversioned_database(settings, tmp_path):
    old_db = tmp_path / "legacy.db"
    with sqlite3.connect(old_db) as connection:
        connection.execute(LEGACY_SQL)
        connection.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?)",
            (LARGE_ID, "handle", "Legacy", None, "2022-01-01", "2022-02-01", 1),
        )

    database = Database(replace(settings, database_url=f"sqlite+aiosqlite:///{old_db.as_posix()}"))
    try:
        with pytest.raises(RuntimeError, match="schema is out of date"):
            await require_current_schema(database)
        await upgrade(database)
        await upgrade(database)
        assert await current(database) == ("0003_registration_alerts",)
        await require_current_schema(database)
        repository = UserRepository(database.sessions, "sqlite")
        user = await repository.get_by_id(LARGE_ID)
        assert user.username == "handle"
        assert user.language == "fa"
        assert user.joined_at == datetime(2022, 1, 1)
        assert user.last_seen_at == datetime(2022, 2, 1)
        assert user.is_blocked is True
    finally:
        await database.close()


async def test_registration_is_atomic_and_preserves_preferences(database):
    repository = UserRepository(database.sessions, "sqlite")
    results = await asyncio.gather(
        *(repository.register(LARGE_ID, "Old", "initial", "fa") for _ in range(12))
    )
    assert sum(created for _, created in results) == 1
    joined_at = results[0][0].joined_at
    assert await repository.update_language(LARGE_ID, "en")
    assert await repository.set_blocked(LARGE_ID, True)
    user, created = await repository.register(LARGE_ID, "New", None, "fa")
    assert not created
    assert (user.first_name, user.username, user.language, user.is_blocked) == (
        "New",
        None,
        "en",
        True,
    )
    assert user.joined_at == joined_at
    assert await repository.count_all_users() == 1
    assert await repository.count_users_by_language("en") == 1
    assert await repository.count_users_by_language("fa") == 0
    assert await repository.counts_by_language() == {"en": 1}
    assert not await repository.update_language(123, "fa")


async def test_last_seen_is_updated_only_at_the_activity_interval(database):
    repository = UserRepository(database.sessions, "sqlite")
    users = UserService(repository, 300)
    user, _ = await users.register(1, "User", None, "en")
    created_at = user.last_seen_at
    await users.update_activity(user)
    assert user.last_seen_at == created_at

    old = datetime(2000, 1, 1)
    async with database.sessions.begin() as session:
        await session.execute(update(User).where(User.telegram_id == 1).values(last_seen_at=old))
    user = await users.get_user(1)
    assert user.last_seen_at == old
    await users.update_activity(user)
    assert user.last_seen_at > created_at
    assert (await users.get_user(1)).last_seen_at == user.last_seen_at


async def test_feedback_submission_is_idempotent(database):
    users = UserRepository(database.sessions, "sqlite")
    feedback = FeedbackRepository(database.sessions, "sqlite")
    await users.register(LARGE_ID, "User", None, "en")
    await feedback.submit("a" * 32, LARGE_ID, "original")
    await feedback.submit("a" * 32, LARGE_ID, "duplicate")
    async with database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Feedback)) == 1
        assert await session.scalar(select(Feedback.body)) == "original"


@pytest.mark.skipif(
    not os.getenv("TEST_POSTGRES_URL"), reason="Requires a dedicated empty PostgreSQL test database"
)
async def test_postgresql_upgrade_and_storage(settings):
    database = Database(replace(settings, database_url=os.environ["TEST_POSTGRES_URL"]))
    try:
        async with database.engine.connect() as connection:
            tables = await connection.run_sync(lambda conn: inspect(conn).get_table_names())
        assert not tables, "TEST_POSTGRES_URL must point to an empty disposable database"
        async with database.engine.begin() as connection:
            await connection.exec_driver_sql(LEGACY_SQL.replace("DATETIME", "TIMESTAMP"))
            await connection.exec_driver_sql(
                "INSERT INTO users VALUES (1, 'legacy', 'Original', NULL, "
                "'2022-01-01', '2022-02-01', 1)"
            )
        await upgrade(database)
        await require_current_schema(database)
        users = UserRepository(database.sessions, "postgresql")
        legacy = await users.get_by_id(1)
        assert legacy.is_blocked and legacy.language == "fa"
        assert (await users.register(LARGE_ID, "User", None, "en"))[1]
        assert await users.count_all_users() == 2
        await FeedbackRepository(database.sessions, "postgresql").submit("a" * 32, LARGE_ID, "body")
    finally:
        await database.close()
