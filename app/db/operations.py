"""
Высокоуровневый фасад над app.db.crud.

Модуль tg_bot (и любой другой код вне app/db/) работает с базой ТОЛЬКО через
эти функции — они сами открывают и закрывают сессию, наружу отдают простые
типы (int, str, кортежи), а не объекты SQLAlchemy.
"""
from typing import List, Optional, Tuple
from datetime import datetime

from app.db import crud
from app.db.database import get_session


def get_or_create_user(
    telegram_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
) -> int:
    """Возвращает внутренний id пользователя в БД, создавая запись при необходимости."""
    with get_session() as session:
        user = crud.get_user_by_telegram_id(session, telegram_id)
        if user is None:
            user = crud.create_user(session, telegram_id, username, first_name, last_name)
        return user.id


def get_user_thread_id(telegram_id: int) -> Optional[str]:
    """Id треда Yandex Assistant для этого пользователя (для продолжения диалога)."""
    with get_session() as session:
        user = crud.get_user_by_telegram_id(session, telegram_id)
        return user.yandex_thread_id if user else None


def save_user_thread_id(telegram_id: int, thread_id: str) -> None:
    with get_session() as session:
        user = crud.get_user_by_telegram_id(session, telegram_id)
        if user is not None:
            crud.update_user_thread(session, user, thread_id)


def log_interaction(telegram_id: int, question: str, answer: str) -> None:
    """Сохраняет пару вопрос/ответ в историю пользователя."""
    with get_session() as session:
        user = crud.get_user_by_telegram_id(session, telegram_id)
        if user is None:
            user = crud.create_user(session, telegram_id, None, None, None)
        crud.add_interaction(session, user.id, question, answer)


def get_history(telegram_id: int, limit: int = 10) -> List[Tuple[str, str, datetime]]:
    with get_session() as session:
        user = crud.get_user_by_telegram_id(session, telegram_id)
        if user is None:
            return []
        rows = crud.get_last_interactions(session, user.id, limit)
        return [(r.question, r.answer, r.created_at) for r in rows]


def get_stats() -> Tuple[int, int]:
    """(количество пользователей, количество заданных вопросов) — для админ-команды бота."""
    with get_session() as session:
        return crud.count_users(session), crud.count_interactions(session)
