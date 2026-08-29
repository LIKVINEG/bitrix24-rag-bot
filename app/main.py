import argparse
import logging

from app.parser import build_knowledge_base

try:
    from app.tg_bot import run_bot
except ImportError:
    from app.bot import run_bot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

def main():
    parser = argparse.ArgumentParser(description="Bitrix24 RAG Telegram Bot")
    parser.add_argument("--update-kb", action="store_true", help="Спарсить и пересобрать базу Qdrant")
    args = parser.parse_args()

    if args.update_kb:
        logging.info("Запуск парсинга и наполнения локальной базы Qdrant...")
        build_knowledge_base()
        logging.info("База знаний Qdrant успешно обновлена!")
    else:
        run_bot()

if __name__ == "__main__":
    main()