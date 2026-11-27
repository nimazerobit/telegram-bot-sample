"""Load and validate translation catalogs once at startup."""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from string import Formatter
from zoneinfo import ZoneInfo

from aiogram.utils.text_decorations import markdown_decoration
from babel import Locale, UnknownLocaleError
from babel.dates import format_datetime
from babel.numbers import format_decimal

logger = logging.getLogger(__name__)
CODE = re.compile(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*")
LOCALE_METADATA = {"code": str, "name": str, "native_name": str, "flag": str, "rtl": bool}


@dataclass(frozen=True, slots=True)
class Catalog:
    name: str
    native_name: str
    flag: str
    rtl: bool
    locale: Locale
    messages: dict[str, str]
    fields: dict[str, frozenset[str]]


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate translation key {key!r}")
        result[key] = value
    return result


def _load_catalog(path: Path) -> Catalog:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object)
        if not isinstance(data, dict):
            raise ValueError("Catalog must be a JSON object")
        meta = data.pop("_meta", None)
        if not isinstance(meta, dict) or any(
            not isinstance(meta.get(key), value_type) for key, value_type in LOCALE_METADATA.items()
        ):
            raise ValueError("Missing or invalid locale metadata")
        code = path.stem
        if code != meta["code"] or not CODE.fullmatch(code) or len(f"lang:{code}".encode()) > 64:
            raise ValueError("Locale code must match the filename and fit in a Telegram callback")
        locale = Locale.parse(code, sep="-")
        fields = {}
        if not data:
            raise ValueError("Catalog has no translation strings")
        for key, text in data.items():
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{key!r} must be a non-empty string")
            names = set()
            for _, name, format_spec, conversion in Formatter().parse(text):
                if name is not None:
                    if not name.isidentifier() or format_spec or conversion:
                        raise ValueError(f"{key!r} must use simple named placeholders")
                    names.add(name)
            fields[key] = frozenset(names)
        return Catalog(
            meta["name"], meta["native_name"], meta["flag"], meta["rtl"], locale, data, fields
        )
    except (OSError, ValueError, UnknownLocaleError) as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


class I18nService:
    def __init__(self, directory: Path, default_language: str, timezone: ZoneInfo) -> None:
        self.directory = directory
        self._reload_lock = asyncio.Lock()
        self.default_language = default_language
        self.timezone = timezone
        self._catalogs = {
            file.stem: _load_catalog(file) for file in sorted(directory.glob("*.json"))
        }
        if default_language not in self._catalogs:
            raise ValueError(f"Default language {default_language!r} is missing from {directory}")
        default = self._catalogs[default_language]
        for code, catalog in self._catalogs.items():
            for key, fields in catalog.fields.items():
                if key not in default.fields:
                    raise ValueError(f"{code}.json: {key!r} must exist in the default catalog")
                if fields != default.fields[key]:
                    raise ValueError(
                        f"{code}.json: {key!r} placeholder names differ from the default"
                    )
            if missing := default.messages.keys() - catalog.messages.keys():
                logger.warning(
                    "Catalog uses default translations",
                    extra={"fields": {"locale": code, "missing": sorted(missing)}},
                )

    async def reload(self) -> None:
        async with self._reload_lock:
            replacement = await asyncio.to_thread(
                I18nService, self.directory, self.default_language, self.timezone
            )
            current = self._catalogs[self.default_language].fields
            updated = replacement._catalogs[self.default_language].fields
            if any(updated.get(key) != fields for key, fields in current.items()):
                raise ValueError("The fallback catalog removed a key or changed its placeholders")
            self._catalogs = replacement._catalogs

    def languages(self) -> tuple[str, ...]:
        return tuple(self._catalogs)

    def supports(self, language: str) -> bool:
        return language in self._catalogs

    def resolve(self, language: str | None) -> str:
        code = (language or "").replace("_", "-").lower()
        while code:
            if self.supports(code):
                return code
            code = code.rpartition("-")[0]
        return self.default_language

    def catalog(self, language: str) -> Catalog:
        return self._catalogs[self.resolve(language)]

    def get(self, key: str, locale: str, /, **values: object) -> str:
        template = self.catalog(locale).messages.get(key)
        if template is None:
            template = self._catalogs[self.default_language].messages[key]
        return template.format(**values)

    def markdown(self, key: str, locale: str, /, **values: object) -> str:
        """Render menu text with catalog-controlled bold and escaped placeholder values."""
        template = self.catalog(locale).messages.get(key)
        if template is None:
            template = self._catalogs[self.default_language].messages[key]
        chunks = []
        for literal, name, _, _ in Formatter().parse(template):
            chunks.append("*".join(markdown_decoration.quote(part) for part in literal.split("*")))
            if name is not None:
                chunks.append(markdown_decoration.quote(str(values[name])))
        return "".join(chunks)

    def number(self, value: int, language: str) -> str:
        return format_decimal(
            value, locale=self.catalog(language).locale, numbering_system="default"
        )

    def date(self, value: datetime, language: str) -> str:
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return format_datetime(
            value, "medium", tzinfo=self.timezone, locale=self.catalog(language).locale
        )

    def isolate(self, value: str, language: str) -> str:
        return f"\u2068{value}\u2069" if self.catalog(language).rtl else value
