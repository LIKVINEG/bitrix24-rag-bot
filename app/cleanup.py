import logging
import shutil
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)


def clear_parsed_docs() -> int:
    docs_dir = Path(settings.parsed_docs_dir)
    if not docs_dir.exists():
        return 0

    removed = 0
    for file_path in docs_dir.glob("*.txt"):
        file_path.unlink()
        removed += 1

    logger.info("Удалено старых файлов документации: %s", removed)
    return removed


def clear_pycache(root: str = ".") -> int:
    removed = 0
    for cache_dir in Path(root).rglob("__pycache__"):
        shutil.rmtree(cache_dir, ignore_errors=True)
        removed += 1
    return removed


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    clear_parsed_docs()
    clear_pycache()
