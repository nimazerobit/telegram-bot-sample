import pytest

from config.settings import Settings
from database.db import Database
from database.migrate import upgrade


@pytest.fixture
def settings(tmp_path):
    return Settings(
        bot_token="123456:offline-telegram-test-token",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        admin_ids=frozenset({100}),
    )


@pytest.fixture
async def database(settings):
    database = Database(settings)
    try:
        await database.prepare()
        await upgrade(database)
        yield database
    finally:
        await database.close()
