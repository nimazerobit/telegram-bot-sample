import logging
from uuid import uuid4

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from database.models import User
from database.repositories.feedback_repository import FeedbackRepository
from menus.callbacks import Action, FeedbackAction, FeedbackCallback, MenuCallback
from menus.layout import Menus
from menus.response import CallbackResponse
from middlewares.user_context import UserContext

logger = logging.getLogger(__name__)
MAX_FEEDBACK_LENGTH = 1000


class FeedbackFlow(StatesGroup):
    draft = State()
    confirm = State()


async def _begin(state: FSMContext) -> str:
    request_id = uuid4().hex
    await state.set_data({"request_id": request_id})
    await state.set_state(FeedbackFlow.draft)
    return request_id


async def open_feedback(
    callback: CallbackQuery,
    state: FSMContext,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
) -> None:
    await response.answer()
    request_id = await _begin(state)
    language = context.language
    await response.edit(
        menus.i18n.markdown("feedback_prompt", language, limit=MAX_FEEDBACK_LENGTH),
        menus.feedback(language, request_id, confirm=False),
    )


async def collect_feedback(
    message: Message, state: FSMContext, context: UserContext, menus: Menus
) -> None:
    language = context.language
    body = (message.text or "").strip()
    if not 1 <= len(body) <= MAX_FEEDBACK_LENGTH:
        await message.answer(
            menus.i18n.get("feedback_invalid", language, limit=MAX_FEEDBACK_LENGTH)
        )
        return

    request_id = (await state.update_data(body=body))["request_id"]
    await state.set_state(FeedbackFlow.confirm)
    await message.answer(
        menus.i18n.markdown(
            "feedback_review", language, feedback=menus.i18n.isolate(body, language)
        ),
        parse_mode="MarkdownV2",
        reply_markup=menus.feedback(language, request_id, confirm=True),
    )


async def feedback_action(
    callback: CallbackQuery,
    callback_data: FeedbackCallback,
    state: FSMContext,
    user: User,
    context: UserContext,
    menus: Menus,
    response: CallbackResponse,
    feedback: FeedbackRepository,
) -> None:
    i18n = menus.i18n
    language = context.language
    draft = await state.get_data()
    phase = await state.get_state()
    action = callback_data.action
    valid_phase = phase == FeedbackFlow.confirm.state or (
        phase == FeedbackFlow.draft.state and action == FeedbackAction.CANCEL
    )
    if not valid_phase or draft.get("request_id") != callback_data.request_id:
        await response.answer(i18n.get("button_expired", language), alert=True)
        return
    await response.answer()

    if action == FeedbackAction.BACK:
        request_id = await _begin(state)
        await response.edit(
            i18n.markdown("feedback_prompt", language, limit=MAX_FEEDBACK_LENGTH),
            menus.feedback(language, request_id, confirm=False),
        )
        return

    if action == FeedbackAction.SUBMIT:
        await feedback.submit(callback_data.request_id, user.telegram_id, draft["body"])
        logger.info(
            "Feedback submitted", extra={"fields": {"request_id": callback_data.request_id}}
        )
    await state.clear()
    key = "feedback_saved" if action == FeedbackAction.SUBMIT else "flow_cancelled"
    await response.edit(i18n.markdown(key, language), menus.page(language, parent=Action.HELP))


def create_router() -> Router:
    router = Router(name="feedback")
    router.callback_query.register(open_feedback, MenuCallback.filter(F.action == Action.FEEDBACK))
    router.callback_query.register(feedback_action, FeedbackCallback.filter())
    router.message.register(collect_feedback, FeedbackFlow.draft, F.text & ~F.text.startswith("/"))
    router.message.register(collect_feedback, FeedbackFlow.draft, F.text.is_(None))
    return router
