import logging

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from app.config import settings
from app.db import operations as db
from app.yandex_assistant import ask, transcribe_voice

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Привет! Я бот-помощник по документации Bitrix24 REST API.\n\n"
    "Задай вопрос — например: «Как получить список пользователей через REST?» — "
    "и я найду ответ в документации apidocs.bitrix24.ru.\n\n"
    "/history — последние вопросы"
)


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    db.get_or_create_user(user.id, user.username, user.first_name, user.last_name)
    await update.message.reply_text(WELCOME_TEXT)


async def history_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    rows = db.get_history(user.id, limit=5)
    if not rows:
        await update.message.reply_text("Пока нет истории вопросов.")
        return
    lines = [f"• {question}" for question, _answer, _ts in reversed(rows)]
    await update.message.reply_text("Последние вопросы:\n" + "\n".join(lines))


async def _answer_question(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str) -> None:
    user = update.effective_user
    db.get_or_create_user(user.id, user.username, user.first_name, user.last_name)

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    thread_id = db.get_user_thread_id(user.id)
    try:
        answer, new_thread_id = ask(question, thread_id)
    except Exception:
        logger.exception("Ошибка при обращении к Yandex Assistant")
        await update.message.reply_text(
            "Не получилось получить ответ от ассистента. Попробуй ещё раз чуть позже."
        )
        return

    if new_thread_id != thread_id:
        db.save_user_thread_id(user.id, new_thread_id)

    db.log_interaction(user.id, question, answer)
    await update.message.reply_text(answer)


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _answer_question(update, context, update.message.text)


async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        tg_file = await update.message.voice.get_file()
        audio_bytes = bytes(await tg_file.download_as_bytearray())
        question = transcribe_voice(audio_bytes)
    except Exception:
        logger.exception("Ошибка распознавания голосового сообщения")
        await update.message.reply_text(
            "Не получилось распознать голосовое сообщение. Попробуй ещё раз или напиши вопрос текстом."
        )
        return

    await update.message.reply_text(f"Распознал вопрос: «{question}»")
    await _answer_question(update, context, question)


def build_application() -> Application:
    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", start_handler))
    application.add_handler(CommandHandler("history", history_handler))
    application.add_handler(MessageHandler(filters.VOICE, voice_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    return application


def run_bot() -> None:
    application = build_application()
    logger.info("Бот запущен, жду сообщения...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)