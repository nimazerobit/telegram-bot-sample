from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class Action(StrEnum):
    MAIN = "main"
    PROFILE = "profile"
    SETTINGS = "settings"
    LANGUAGE = "lang"
    ABOUT = "about"
    HELP = "help"
    FEEDBACK = "feedback"
    ADMIN = "admin"
    ADMIN_BLOCK = "admin_block"
    ADMIN_UNBLOCK = "admin_unblock"
    CANCEL = "cancel"


class MenuCallback(CallbackData, prefix="menu"):
    action: Action


class LanguageCallback(CallbackData, prefix="lang"):
    code: str


class OnboardingCallback(CallbackData, prefix="onboard"):
    code: str


class FeedbackAction(StrEnum):
    BACK = "back"
    CANCEL = "cancel"
    SUBMIT = "submit"


class FeedbackCallback(CallbackData, prefix="feedback"):
    action: FeedbackAction
    request_id: str
