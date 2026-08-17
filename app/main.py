"""
Точка входа в приложение — "общий модуль", соединяющий все остальные.

Обновить базу знаний (спарсить документацию заново + пересобрать индекс Yandex):
    python -m app.main --update-kb

Запустить Telegram-бота (нужно, чтобы база знаний уже была построена):
    python -m app.main
"""
import argparse
import logging

from app.cleanup import clear_parsed_docs
from app.db.database import init_db
from app.parser import parse_documentation
from app.tg_bot import run_bot
from app.yandex_assistant import rebuild_knowledge_base

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)


def update_knowledge_base() -> None:
    logger.info("Обновляю базу знаний...")
    clear_parsed_docs()
    saved = parse_documentation()
    logger.info("Спарсено страниц документации: %s", saved)
    rebuild_knowledge_base()
    logger.info("База знаний обновлена.")


def main() -> None:
    arg_parser = argparse.ArgumentParser(description="Bitrix24 RAG Telegram Bot")
    arg_parser.add_argument(
        "--update-kb",
        action="store_true",
        help="Спарсить документацию заново и пересобрать индекс Yandex Assistant",
    )
    args = arg_parser.parse_args()

    init_db()

    if args.update_kb:
        update_knowledge_base()
        return

    run_bot()


if __name__ == "__main__":
    main()
