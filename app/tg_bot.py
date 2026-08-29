import asyncio
import html
import logging
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.request import HTTPXRequest

from app.config import settings
from app.db import operations as db
from app.yandex_assistant import YandexAIHandler, transcribe_voice
from app.searcher import BitrixRAGSearcher
from app.parser import build_knowledge_base

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Привет! Я бот-помощник по документации Bitrix24 REST API.\n\n"
    "Задай вопрос — например: «Как получить список пользователей через REST?» — "
    "и я найду ответ в документации apidocs.bitrix24.ru.\n\n"
    "/history — последние вопросы и ответы"
)

ai_handler = None
searcher = None

async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await asyncio.to_thread(db.get_or_create_user, user.id, user.username, user.first_name, user.last_name)
    await update.message.reply_text(WELCOME_TEXT)

async def history_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    rows = await asyncio.to_thread(db.get_history, user.id, limit=5)
    if not rows:
        await update.message.reply_text("Пока нет истории вопросов.")
        return

    blocks = []
    for question, answer, _ts in reversed(rows):
        q_clean = html.escape(question)
        a_clean = html.escape(answer)
        blocks.append(f"❓ <b>Вопрос:</b> {q_clean}\n💬 <b>Ответ:</b> {a_clean}")
    
    await update.message.reply_text(
        "\n\n───────────────\n\n".join(blocks),
        parse_mode=ParseMode.HTML
    )

async def _answer_question(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str, msg_to_edit=None) -> None:
    user = update.effective_user
    await asyncio.to_thread(db.get_or_create_user, user.id, user.username, user.first_name, user.last_name)

    try:
        context_data = await asyncio.to_thread(searcher.search_context, question)
        answer_text = await asyncio.to_thread(ai_handler.get_answer, question, context_data)
        await asyncio.to_thread(db.log_interaction, user.id, question, answer_text)
        
        if msg_to_edit:
            await msg_to_edit.edit_text(answer_text)
        else:
            await update.message.reply_text(text=answer_text)
            
    except Exception as e:
        logger.exception("Ошибка при обработке вопроса")
        error_text = "Произошла ошибка при обработке вашего запроса. Попробуйте позже."
        if msg_to_edit:
            await msg_to_edit.edit_text(error_text)
        else:
            await update.message.reply_text(error_text)

async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text:
        return
    
    msg = await update.message.reply_text("Ищу релевантную информацию в базе знаний...")
    await _answer_question(update, context, update.message.text, msg_to_edit=msg)

async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("Распознаю голосовое сообщение...")
    try:
        tg_file = await update.message.voice.get_file()
        audio_bytes = bytes(await tg_file.download_as_bytearray())
        question = await asyncio.to_thread(transcribe_voice, audio_bytes)
    except Exception:
        logger.exception("Ошибка распознавания голосового сообщения")
        await msg.edit_text("Не получилось распознать голосовое сообщение. Напишите вопрос текстом.")
        return

    await msg.edit_text(f"🗣 Распознал вопрос: «{question}»\n\nИщу информацию в базе...")
    await _answer_question(update, context, question, msg_to_edit=msg)

async def admin_updatekb_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user.id not in settings.admin_telegram_ids:
        return
        
    await update.message.reply_text("Начинаю парсинг и обновление базы Qdrant...")
    try:
        await asyncio.to_thread(build_knowledge_base)
        await update.message.reply_text("Готово, база знаний Qdrant успешно обновлена!")
    except Exception as e:
        logger.exception("Ошибка при обновлении базы знаний")
        await update.message.reply_text(f"Ошибка при обновлении: {e}")

def run_bot() -> None:
    global ai_handler, searcher
    ai_handler = YandexAIHandler()
    searcher = BitrixRAGSearcher()

    request_config = HTTPXRequest(
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )

    application = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .request(request_config)
        .build()
    )

    application.add_handler(CommandHandler("start", start_handler))
    application.add_handler(CommandHandler("history", history_handler))
    application.add_handler(CommandHandler("admin_updatekb", admin_updatekb_handler))
    application.add_handler(MessageHandler(filters.VOICE, voice_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    
    logger.info("Бот запущен на RAG-архитектуре Qdrant...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)