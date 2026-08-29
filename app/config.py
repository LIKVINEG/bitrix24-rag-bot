import os
from dataclasses import dataclass
from typing import Optional

from dotenv import load_dotenv

load_dotenv()


def _get_env(name: str, required: bool = True, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name, default)
    if required and not value:
        raise RuntimeError(
            f"Переменная окружения {name} не найдена. "
            f"Проверь файл .env в корне проекта (список полей — в README.md)."
        )
    return value


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str

    yandex_api_key: str
    yandex_folder_id: str
    yandex_gpt_model: str

    database_url: str

    bitrix_docs_url: str
    parsed_docs_dir: str
    parser_max_pages: int
    parser_headless: bool
    bitrix_docs_include_prefixes: tuple

    admin_telegram_ids: frozenset


def _parse_admin_ids(raw: Optional[str]) -> frozenset:
    if not raw:
        return frozenset()
    ids = set()
    for part in raw.split(","):
        part = part.strip()
        if part:
            ids.add(int(part))
    return frozenset(ids)


def _parse_prefixes(raw: Optional[str]) -> tuple:
    if not raw or not raw.strip():
        return ("/api-reference/",)
    return tuple(p.strip() for p in raw.split(",") if p.strip())


def load_settings() -> Settings:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        db_user = _get_env("DB_USER")
        db_password = _get_env("DB_PASSWORD")
        db_host = _get_env("DB_HOST", required=False, default="localhost")
        db_port = _get_env("DB_PORT", required=False, default="5432")
        db_name = _get_env("DB_NAME")
        database_url = (
            f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"
        )

    return Settings(
        telegram_bot_token=_get_env("TELEGRAM_BOT_TOKEN"),
        yandex_api_key=_get_env("YANDEX_API_KEY"),
        yandex_folder_id=_get_env("YANDEX_FOLDER_ID"),
        yandex_gpt_model=_get_env("YANDEX_GPT_MODEL", required=False, default="yandexgpt"),
        database_url=database_url,
        bitrix_docs_url=_get_env(
            "BITRIX_DOCS_URL", required=False, default="https://apidocs.bitrix24.ru/"
        ),
        parsed_docs_dir=_get_env(
            "PARSED_DOCS_DIR", required=False, default="data/parsed_docs"
        ),
        parser_max_pages=int(_get_env("PARSER_MAX_PAGES", required=False, default="480")),
        parser_headless=_get_env(
            "PARSER_HEADLESS", required=False, default="true"
        ).lower() == "true",
        bitrix_docs_include_prefixes=_parse_prefixes(
            os.getenv("BITRIX_DOCS_INCLUDE_PREFIXES", "/api-reference/")
        ),
        admin_telegram_ids=_parse_admin_ids(os.getenv("ADMIN_TELEGRAM_IDS")),
    )


settings = load_settings()
