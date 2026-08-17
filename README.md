# Bitrix24 API RAG Bot

Telegram-бот на базе Yandex Assistant (YandexGPT + RAG), отвечающий разработчикам
на вопросы по документации Bitrix24 REST API (https://apidocs.bitrix24.ru/).

## Архитектура

```
app/
  config.py            — загрузка .env, настройки
  db/
    database.py         — подключение к PostgreSQL (SQLAlchemy engine/session)
    models.py            — ORM-модели: User, Interaction
    crud.py               — низкоуровневые операции с БД
    operations.py         — фасад над crud.py для остальных модулей
  parser.py             — Selenium-парсер документации Bitrix24
  yandex_assistant.py  — построение базы знаний + обращение к Yandex Assistant (RAG)
  tg_bot.py            — приём/обработка сообщений Telegram
  cleanup.py           — очистка временных файлов
  main.py              — точка входа, соединяет все модули
```

Поток данных: `parser.py` парсит документацию → сохраняет `.txt`-файлы в
`data/parsed_docs/` → `yandex_assistant.py` загружает их в Yandex Cloud и строит
поисковый индекс (search index) → создаёт ассистента поверх этого индекса →
`tg_bot.py` при каждом вопросе пользователя вызывает `yandex_assistant.ask()`
и сохраняет пару вопрос/ответ в PostgreSQL через `db/operations.py`.

## Переменные окружения (.env)

Скопируй `.env.example` в `.env` и заполни:

| Переменная | Обязательна | Описание |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | да | Токен бота от @BotFather в Telegram |
| `YANDEX_API_KEY` | да | API-ключ сервисного аккаунта Yandex Cloud с доступом к AI Studio / YandexGPT |
| `YANDEX_FOLDER_ID` | да | Id каталога (folder) в Yandex Cloud |
| `YANDEX_GPT_MODEL` | нет (по умолчанию `yandexgpt`) | Алиас модели YandexGPT |
| `DATABASE_URL` | да* | Строка подключения к PostgreSQL целиком, например `postgresql+psycopg2://user:pass@localhost:5432/dbname` |
| `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME` | да, если не задан `DATABASE_URL` | Альтернатива — задать параметры БД по отдельности |
| `BITRIX_DOCS_URL` | нет (по умолчанию `https://apidocs.bitrix24.ru/`) | С какой страницы парсер начинает обход |
| `PARSED_DOCS_DIR` | нет (по умолчанию `data/parsed_docs`) | Куда парсер сохраняет .txt-файлы |
| `PARSER_MAX_PAGES` | нет (по умолчанию `60`) | Лимит страниц за один обход (защита от бесконечного парсинга) |
| `PARSER_HEADLESS` | нет (по умолчанию `true`) | Запускать Chrome в headless-режиме |

Пример заполненного `.env` — см. `.env.example` в корне репозитория.

## Установка и запуск (Windows, venv, VS Code)

1. Клонировать репозиторий и открыть папку в VS Code.
2. Создать и активировать виртуальное окружение:
   ```
   python -m venv venv
   venv\Scripts\activate
   ```
3. Установить зависимости:
   ```
   pip install -r requirements.txt
   ```
4. Установить PostgreSQL и создать базу данных (через pgAdmin или psql):
   ```sql
   CREATE DATABASE bitrix24_rag_bot;
   ```
5. Скопировать `.env.example` → `.env` и заполнить реальными значениями.
6. Собрать базу знаний (спарсить документацию + построить индекс в Yandex Cloud):
   ```
   python -m app.main --update-kb
   ```
   Эта команда сама создаст таблицы в БД, если их ещё нет.
7. Запустить бота:
   ```
   python -m app.main
   ```
8. Написать боту в Telegram `/start` и задать вопрос по API Bitrix24.

## Обновление базы знаний

Документация Bitrix24 меняется, поэтому базу знаний можно пересобрать в любой
момент повторным запуском:
```
python -m app.main --update-kb
```

## Соответствие доп. требованиям практики

- ✅ `requirements.txt` со всеми зависимостями
- ✅ Секреты — только через `.env`, загрузка через `load_dotenv()` (`app/config.py`)
- ✅ `.gitignore` — исключены `venv/`, `.env`, кэш, временные данные парсера
- ✅ БД — PostgreSQL + SQLAlchemy (`app/db/`)
- ⬜ Публичный репозиторий на GitHub — создать и запушить
- ⬜ Видео-демонстрация работы — записать после финального тестирования
