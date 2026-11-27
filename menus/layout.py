from aiogram.types import DisabledButton, InlineKeyboardButton, InlineKeyboardMarkup

from menus.callbacks import (
    Action,
    FeedbackAction,
    FeedbackCallback,
    LanguageCallback,
    MenuCallback,
    OnboardingCallback,
)
from services.i18n import I18nService

MAIN_ENTRIES = (
    ("menu_profile", Action.PROFILE),
    ("menu_settings", Action.SETTINGS),
    ("menu_help", Action.HELP),
    ("menu_about", Action.ABOUT),
)


class Menus:
    def __init__(self, i18n: I18nService) -> None:
        self.i18n = i18n

    def button(self, language: str, key: str, action: Action) -> InlineKeyboardButton:
        return InlineKeyboardButton(
            text=self.i18n.get(key, language),
            callback_data=MenuCallback(action=action).pack(),
            style={
                "back": "primary",
                "admin_block": "danger",
                "admin_unblock": "success",
                "cancel": "danger",
            }.get(key),
        )

    def page(
        self,
        language: str,
        *entries: tuple[str, Action],
        parent: Action = Action.MAIN,
    ) -> InlineKeyboardMarkup:
        rows = [[self.button(language, key, action)] for key, action in entries]
        rows.append([self.button(language, "back", parent)])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    def main(self, language: str, *, admin: bool = False) -> InlineKeyboardMarkup:
        entries = MAIN_ENTRIES + ((("menu_admin", Action.ADMIN),) if admin else ())
        return InlineKeyboardMarkup(
            inline_keyboard=[[self.button(language, key, action)] for key, action in entries],
        )

    def languages(self, current: str | None) -> InlineKeyboardMarkup:
        buttons = []
        for language in self.i18n.languages():
            catalog = self.i18n.catalog(language)
            active = current == language
            label = f"{catalog.flag} {catalog.native_name}"
            if active:
                buttons.append(
                    InlineKeyboardButton(
                        text=f"{label} ✓", disabled=DisabledButton(), style="success"
                    )
                )
                continue
            buttons.append(
                InlineKeyboardButton(
                    text=label,
                    callback_data=(
                        LanguageCallback(code=language)
                        if current
                        else OnboardingCallback(code=language)
                    ).pack(),
                )
            )
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        if current is not None:
            rows.append([self.button(current, "back", Action.SETTINGS)])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    def feedback(self, language: str, request_id: str, *, confirm: bool) -> InlineKeyboardMarkup:
        def button(key: str, action: FeedbackAction) -> InlineKeyboardButton:
            return InlineKeyboardButton(
                text=self.i18n.get(key, language),
                callback_data=FeedbackCallback(action=action, request_id=request_id).pack(),
                style={
                    FeedbackAction.BACK: "primary",
                    FeedbackAction.CANCEL: "danger",
                    FeedbackAction.SUBMIT: "success",
                }[action],
            )

        rows = [[button("cancel", FeedbackAction.CANCEL)]]
        if confirm:
            rows.insert(
                0, [button("back", FeedbackAction.BACK), button("submit", FeedbackAction.SUBMIT)]
            )
        return InlineKeyboardMarkup(inline_keyboard=rows)
