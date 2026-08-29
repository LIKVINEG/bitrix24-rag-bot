"""
Низкоуровневые CRUD-функции. Каждая принимает уже открытую сессию SQLAlchemy.

Модули за пределами app/db/ (tg_bot, main и т.д.) не должны импортировать
этот файл напрямую — используйте app.db.operations.
"""
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Interaction, User


def get_user_by_telegram_id(session: Session, telegram_id: int) -> Optional[User]:
    stmt = select(User).where(User.telegram_id == telegram_id)
    return session.scalars(stmt).first()


def create_user(
    session: Session,
    telegram_id: int,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
) -> User:
    user = User(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
    )
    session.add(user)
    session.flush()  # чтобы user.id был доступен до коммита
    return user


def update_user_thread(session: Session, user: User, thread_id: str) -> None:
    user.yandex_thread_id = thread_id
    session.add(user)


def add_interaction(session: Session, user_id: int, question: str, answer: str) -> Interaction:
    interaction = Interaction(user_id=user_id, question=question, answer=answer)
    session.add(interaction)
    return interaction


def get_last_interactions(session: Session, user_id: int, limit: int = 10) -> List[Interaction]:
    stmt = (
        select(Interaction)
        .where(Interaction.user_id == user_id)
        .order_by(Interaction.created_at.desc())
        .limit(limit)
    )
    return list(session.scalars(stmt))


def count_users(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User)) or 0


def count_interactions(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Interaction)) or 0
