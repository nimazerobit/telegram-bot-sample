import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import (
    AnswerCallbackQuery,
    CopyMessage,
    EditMessageReplyMarkup,
    EditMessageText,
    GetUpdates,
    SendMessage,
    SetMyCommands,
)
from sqlalchemy import func, select

from database.models import Feedback
from main import build_dispatcher
from middlewares.observability import PollingReadinessMiddleware
from services.commands import COMMANDS, configure_commands
from services.i18n import I18nService


class TelegramSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.edit_error = None

    async def make_request(self, bot, method, timeout=None):  # noqa: ASYNC109 - BaseSession interface
        self.calls.append(method)
        if isinstance(method, EditMessageText) and self.edit_error:
            error, self.edit_error = self.edit_error, None
            raise TelegramBadRequest(method, error)
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


class Chat:
    def __init__(self, bot, dispatcher, session):
        self.bot = bot
        self.dispatcher = dispatcher
        self.session = session
        self.update_id = 0

    @staticmethod
    def sender(user_id):
        return {"id": user_id, "is_bot": False, "first_name": "Test User", "language_code": "en-US"}

    def message(self, user_id, text, *, group=False):
        return {
            "message_id": self.update_id + 1,
            "date": 1700000000,
            "chat": {"id": -200 if group else user_id, "type": "group" if group else "private"},
            "from": self.sender(user_id),
            "text": text,
        }

    async def update(self, **event):
        before = len(self.session.calls)
        self.update_id += 1
        await self.dispatcher.feed_raw_update(self.bot, {"update_id": self.update_id, **event})
        return self.session.calls[before:]

    async def send(self, text, user_id=200, *, group=False):
        return await self.update(message=self.message(user_id, text, group=group))

    async def tap(self, data, user_id=200, *, group=False, inaccessible=False, markup=None):
        message = self.message(user_id, "Previous menu", group=group)
        if markup is not None:
            message["reply_markup"] = markup.model_dump(exclude_none=True)
        if inaccessible:
            message["date"] = 0
        return await self.update(
            callback_query={
                "id": str(self.update_id + 1),
                "from": self.sender(user_id),
                "message": message,
                "chat_instance": str(user_id),
                "data": data,
            }
        )


@pytest.fixture
async def chat(settings, database):
    i18n = I18nService(settings.lang_dir, "en", settings.timezone)
    dispatcher = build_dispatcher(settings, database, i18n)
    session = TelegramSession()
    bot = Bot(settings.bot_token, session=session)
    try:
        yield Chat(bot, dispatcher, session)
    finally:
        await dispatcher.fsm.close()


def callbacks(method):
    markup = method.reply_markup
    return [button.callback_data for row in markup.inline_keyboard for button in row]


def assert_acknowledged_then_edit(calls):
    assert [type(call) for call in calls] == [AnswerCallbackQuery, EditMessageText]
    return calls[-1]


async def test_all_main_buttons_dispatch(chat):
    prompt = (await chat.send("/start"))[-1]
    assert callbacks(prompt) == ["onboard:en", "onboard:fa"]
    assert await chat.dispatcher["users"].get_user(200) is None
    calls = await chat.tap("onboard:en")
    welcome = calls[-1]
    assert isinstance(welcome, EditMessageText)
    assert welcome.text.startswith("✅ Registration successful")
    assert welcome.parse_mode == "MarkdownV2"
    entries = {
        "menu:profile": "Profile",
        "menu:settings": "Settings",
        "menu:help": "Open the main menu",
        "menu:about": chat.dispatcher["i18n"].markdown("about_text", "en"),
    }
    assert callbacks(welcome) == list(entries)
    for callback, expected in entries.items():
        page = assert_acknowledged_then_edit(await chat.tap(callback))
        assert expected in page.text
        assert "menu:main" in callbacks(page)
        assert page.reply_markup.inline_keyboard[-1][-1].icon_custom_emoji_id is None

    assert (await chat.tap("onboard:fa"))[0].show_alert
    assert (await chat.dispatcher["users"].get_user(200)).language == "en"
    repeat = (await chat.send("/start"))[-1]
    assert "Registration successful" not in repeat.text


async def test_commands_and_legacy_language_selection(chat):
    await chat.tap("onboard:en")
    assert "Profile" in (await chat.send("/profile"))[-1].text
    assert "Settings" in (await chat.send("/settings"))[-1].text
    picker = (await chat.send("/language"))[-1]
    assert callbacks(picker) == [None, "lang:fa", "menu:settings"]
    assert picker.reply_markup.inline_keyboard[0][0].disabled is not None
    assert_acknowledged_then_edit(await chat.tap("lang_fa"))
    profile = (await chat.send("/profile"))[-1]
    assert "پروفایل" in profile.text and "\u2068200\u2069" in profile.text
    denied = (await chat.tap("lang:xx"))[0]
    assert denied.show_alert and "دسترس" in denied.text
    welcome = (await chat.send("/start"))[-1]
    assert "خوش آمدید" in welcome.text


async def test_callbacks_acknowledge_repeat_edits_and_recover_inaccessible_messages(chat):
    await chat.tap("onboard:en")
    chat.session.edit_error = "Bad Request: message is not modified"
    assert_acknowledged_then_edit(await chat.tap("menu:settings"))

    recovered = await chat.tap("menu:profile", inaccessible=True)
    assert [type(call) for call in recovered] == [AnswerCallbackQuery, SendMessage]
    assert "Profile" in recovered[-1].text
    chat.session.edit_error = "Bad Request: message to edit not found"
    recovered = await chat.tap("menu:profile")
    assert [type(call) for call in recovered] == [AnswerCallbackQuery, EditMessageText, SendMessage]


async def test_group_callbacks_and_unregistered_selection_are_safe(chat):
    group = (await chat.send("/start", group=True))[-1]
    assert "private chat" in group.text
    assert not await chat.send("/profile", group=True)
    group_tap = await chat.tap("menu:profile", group=True)
    assert len(group_tap) == 1 and group_tap[0].show_alert
    missing = await chat.tap("lang:en")
    assert len(missing) == 1 and "Send /start" in missing[0].text
    unknown = await chat.tap("menu:unknown")
    assert len(unknown) == 1 and "expired" in unknown[0].text


async def test_feedback_back_cancel_and_one_submission(chat, database):
    await chat.tap("onboard:en")
    first_prompt = assert_acknowledged_then_edit(await chat.tap("menu:feedback"))
    assert callbacks(first_prompt)[0].startswith("feedback:cancel:")
    assert "Send text" in (await chat.send("   "))[-1].text
    review = (await chat.send("First draft"))[-1]
    back, submit_old, _ = callbacks(review)
    assert "First draft" in review.text
    assert_acknowledged_then_edit(await chat.tap(back))
    review = (await chat.send("Edited draft"))[-1]
    _, submit, _ = callbacks(review)
    assert submit_old != submit
    stale = await chat.tap(submit_old)
    assert stale[0].show_alert and "expired" in stale[0].text
    saved = assert_acknowledged_then_edit(await chat.tap(submit))
    assert "feedback was saved" in saved.text
    assert (await chat.tap(submit))[0].show_alert
    cancelled = assert_acknowledged_then_edit(
        await chat.tap(callbacks((await chat.tap("menu:feedback"))[-1])[0])
    )
    assert cancelled.text == r"Cancelled\."
    await chat.tap("menu:feedback")
    assert (await chat.send("/cancel"))[-1].text == r"Cancelled\."

    async with database.sessions() as session:
        assert await session.scalar(select(func.count()).select_from(Feedback)) == 1
        assert await session.scalar(select(Feedback.body)) == "Edited draft"


async def test_admin_stats_and_block_enforcement(chat):
    await chat.tap("onboard:en", 200)
    welcome = (await chat.tap("onboard:en", 100))[-1]
    assert "menu:admin" in callbacks(welcome)
    assert "requires admin access" in (await chat.tap("menu:admin", 200))[0].text
    stats = assert_acknowledged_then_edit(await chat.tap("menu:admin", 100))
    assert "*Total users*  2" in stats.text
    assert "English  2" in stats.text

    await chat.tap("menu:admin_block", 100)
    assert "cannot be blocked" in (await chat.send("100", 100))[-1].text
    assert "was blocked" in (await chat.send("200", 100))[-1].text
    assert "restricted" in (await chat.send("/start", 200))[-1].text
    blocked = await chat.tap("menu:profile", 200)
    assert len(blocked) == 1 and blocked[0].show_alert
    await chat.tap("menu:admin_unblock", 100)
    assert "was unblocked" in (await chat.send("200", 100))[-1].text
    assert "Profile" in (await chat.send("/profile", 200))[-1].text


async def test_localized_telegram_command_registration(chat, settings):
    i18n = I18nService(settings.lang_dir, "en", settings.timezone)
    await configure_commands(chat.bot, i18n)
    calls = chat.session.calls
    assert len(calls) == 3 and all(isinstance(call, SetMyCommands) for call in calls)
    assert [call.language_code for call in calls] == [None, "en", "fa"]
    assert tuple(command.command for command in calls[1].commands) == COMMANDS
    assert calls[1].commands[0].description != calls[2].commands[0].description


def test_dispatcher_creation_is_repeatable(chat, settings, database):
    i18n = I18nService(settings.lang_dir, "en", settings.timezone)
    dispatcher = build_dispatcher(settings, database, i18n)
    assert dispatcher.resolve_used_update_types() == ["callback_query", "message"]


async def test_polling_readiness_is_logged_once(chat, caplog):
    caplog.set_level("INFO", logger="middlewares.observability")
    chat.session.middleware(PollingReadinessMiddleware())
    await chat.bot(GetUpdates())
    await chat.bot(GetUpdates())
    assert caplog.messages.count("Telegram polling confirmed") == 1


async def test_admin_alert_preference_and_export_permissions(chat):
    await chat.tap("onboard:en", 100)
    admin_menu = (await chat.tap("menu:admin", 100))[-1].reply_markup
    changes = await chat.tap("menu:alert_on", 100, markup=admin_menu)
    assert [type(call) for call in changes] == [AnswerCallbackQuery, EditMessageReplyMarkup]
    enabled_menu = changes[-1].reply_markup
    changed_rows = [
        (before, after)
        for before, after in zip(
            admin_menu.inline_keyboard, enabled_menu.inline_keyboard, strict=True
        )
        if [button.model_dump(exclude_none=True) for button in before]
        != [button.model_dump(exclude_none=True) for button in after]
    ]
    [(off, on)] = changed_rows
    assert off[0].text.startswith("🔴") and on[0].text.startswith("🟢")
    calls = await chat.tap("onboard:en", 200)
    assert calls[-1].chat_id == 100
    assert "New registration" in calls[-1].text and "Test User" in calls[-1].text
    denied = await chat.tap("menu:export_csv", 200)
    assert len(denied) == 1 and denied[0].show_alert
    page = (await chat.tap("menu:data_controls", 100))[-1]
    assert callbacks(page) == [
        "menu:export_database",
        "menu:export_csv",
        "menu:export_xlsx",
        "menu:admin",
    ]
    document = (await chat.tap("menu:export_csv", 100))[-1]
    assert document.document.filename == "users.csv" and document.protect_content
    changes = await chat.tap("menu:alert_off", 100, markup=enabled_menu)
    assert changes[-1].reply_markup.model_dump(exclude_none=True) == admin_menu.model_dump(
        exclude_none=True
    )
    assert len(await chat.tap("onboard:en", 300)) == 2


async def test_broadcast_copies_reply_in_background_and_checks_admin(chat):
    for user_id in (100, 200, 300):
        await chat.tap("onboard:en", user_id)
    await chat.dispatcher["users"].set_blocked(300, True)
    denied = await chat.send("/broadcast", 200)
    assert "requires admin access" in denied[0].text
    assert "Reply to a message" in (await chat.send("/broadcast", 100))[0].text

    source = chat.message(100, "Announcement")
    source["message_id"] = 50
    command = chat.message(100, "/broadcast 200,200,300,999")
    command["reply_to_message"] = source
    await chat.update(message=command)
    task = chat.dispatcher["broadcast"].task
    assert task is not None
    await task
    copies = [call for call in chat.session.calls if isinstance(call, CopyMessage)]
    assert [(copy.chat_id, copy.from_chat_id, copy.message_id) for copy in copies] == [
        (200, 100, 50)
    ]
    assert "Sent: 1. Failed: 0. Skipped: 2." in chat.session.calls[-1].text
