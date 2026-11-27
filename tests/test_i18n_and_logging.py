import json
import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from config.logging import BotLogFormatter, update_id
from services.i18n import I18nService


def write_catalog(path, code, strings):
    catalog = {
        "_meta": {"code": code, "name": code, "native_name": code, "flag": "", "rtl": code == "fa"},
        **strings,
    }
    (path / f"{code}.json").write_text(json.dumps(catalog), encoding="utf-8")


def test_locales_resolve_and_fall_back_per_key(tmp_path):
    write_catalog(tmp_path, "en", {"hello": "Hi {name}", "back": "Back"})
    write_catalog(tmp_path, "fa", {"hello": "Salam {name}"})
    i18n = I18nService(tmp_path, "en", ZoneInfo("UTC"))
    assert i18n.resolve("FA-ir") == "fa"
    assert i18n.resolve("not-a-locale") == "en"
    assert i18n.get("back", "fa") == "Back"
    assert i18n.get("hello", "fa", name="Sara") == "Salam Sara"
    assert i18n.isolate("123", "fa") == "\u2068123\u2069"


def test_menu_markdown_escapes_text_and_preserves_catalog_bold(tmp_path):
    write_catalog(tmp_path, "en", {"welcome": "*Welcome, {name}!*"})
    i18n = I18nService(tmp_path, "en", ZoneInfo("UTC"))
    assert i18n.markdown("welcome", "en", name="A_[B]*") == r"*Welcome, A\_\[B\]\*\!*"


@pytest.mark.parametrize("invalid", [17, "Salam {person}", "Salam {name.__class__}", "Salam {name"])
def test_bad_translation_shapes_fail_startup(tmp_path, invalid):
    write_catalog(tmp_path, "en", {"hello": "Hi {name}"})
    write_catalog(tmp_path, "fa", {"hello": invalid})
    with pytest.raises(ValueError, match=r"fa\.json"):
        I18nService(tmp_path, "en", ZoneInfo("UTC"))


def test_built_in_locales_and_timezone(settings, monkeypatch, tmp_path):
    monkeypatch.setattr("config.settings.dotenv_values", lambda _path: {})
    monkeypatch.delenv("LANG_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    assert settings.from_env(require_token=False).lang_dir == settings.lang_dir
    i18n = I18nService(settings.lang_dir, "fa", ZoneInfo("Asia/Tehran"))
    date = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)
    assert i18n.languages() == ("en", "fa")
    assert "3:30" in i18n.date(date, "en")
    assert i18n.date(date, "en") != i18n.date(date, "fa")


@pytest.mark.parametrize("style", ["text", "json"])
def test_logging_includes_correlation_and_redacts_secrets(style):
    secret = "123456:offline-telegram-test-token"
    record = logging.LogRecord("test", logging.ERROR, "", 0, "failed %s", (secret,), None)
    record.fields = {"dsn": "postgresql://user:db-password@host/db"}
    handle = update_id.set(42)
    try:
        output = BotLogFormatter(style, (secret, "db-password")).format(record)
    finally:
        update_id.reset(handle)
    assert secret not in output and "db-password" not in output
    assert "update_id" in output and "42" in output
    if style == "json":
        assert json.loads(output)["fields"]["update_id"] == 42


async def test_reload_keeps_live_catalog_when_validation_fails(tmp_path):
    write_catalog(tmp_path, "en", {"hello": "Hi {name}"})
    i18n = I18nService(tmp_path, "en", ZoneInfo("UTC"))
    write_catalog(tmp_path, "en", {"hello": "Welcome {name}"})
    await i18n.reload()
    assert i18n.get("hello", "en", name="Sara") == "Welcome Sara"
    write_catalog(tmp_path, "en", {"hello": "Wrong {person}"})
    with pytest.raises(ValueError, match="placeholders"):
        await i18n.reload()
    assert i18n.get("hello", "en", name="Sara") == "Welcome Sara"
