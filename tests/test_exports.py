import csv
import sqlite3
from contextlib import closing
from zipfile import ZipFile

from database.repositories.user_repository import UserRepository
from services.data_export import export_database, export_users


async def test_exports_preserve_large_ids_and_prevent_spreadsheet_formulas(database, tmp_path):
    repository = UserRepository(database.sessions, "sqlite")
    telegram_id = 4500000000000001
    await repository.register(telegram_id, "=1+1", None, "en")
    folder = tmp_path / "exports"
    folder.mkdir()
    snapshot = await export_database(database, folder)
    with closing(sqlite3.connect(snapshot)) as connection:
        assert connection.execute("select telegram_id from users").fetchone() == (telegram_id,)
    csv_path = await export_users(database, folder, xlsx=False)
    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        row = next(csv.DictReader(file))
        assert row["telegram_id"] == str(telegram_id)
        assert row["first_name"] == "'=1+1"
    xlsx_path = await export_users(database, folder, xlsx=True)
    with ZipFile(xlsx_path) as workbook:
        xml = workbook.read("xl/worksheets/sheet1.xml")
    assert str(telegram_id).encode() in xml and b"=1+1" in xml
    assert b"<f>" not in xml and b' t="inlineStr"' in xml
