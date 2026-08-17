import json
import logging
from pathlib import Path
from typing import Optional, Tuple

import openai
import requests
from yandex_cloud_ml_sdk import YCloudML

from app.config import settings

logger = logging.getLogger(__name__)

SEARCH_INDEX_NAME = "bitrix24-api-docs-index"
STATE_FILE = Path("data/yandex_state.json")
RESPONSES_API_BASE_URL = "https://rest-assistant.api.cloud.yandex.net/v1"
STT_SYNC_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"

ASSISTANT_INSTRUCTION = (
    "Ты — ассистент технической поддержки для разработчиков, работающих с REST API Bitrix24. "
    "Отвечай кратко, по делу, на русском языке, и только на основе информации из базы знаний. "
    "Если ответа нет в документации — честно скажи, что не нашёл информацию, и предложи "
    "проверить официальную документацию на https://apidocs.bitrix24.ru/."
)

_sdk: Optional[YCloudML] = None
_responses_client: Optional[openai.OpenAI] = None
_search_index = None


def _get_sdk() -> YCloudML:
    global _sdk
    if _sdk is None:
        _sdk = YCloudML(folder_id=settings.yandex_folder_id, auth=settings.yandex_api_key)
    return _sdk


def _get_responses_client() -> openai.OpenAI:
    global _responses_client
    if _responses_client is None:
        _responses_client = openai.OpenAI(
            api_key=settings.yandex_api_key,
            base_url=RESPONSES_API_BASE_URL,
            project=settings.yandex_folder_id,
        )
    return _responses_client


def _model_uri() -> str:
    return f"gpt://{settings.yandex_folder_id}/{settings.yandex_gpt_model}"


def _load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def transcribe_voice(audio_bytes: bytes, lang: str = "ru-RU") -> str:
    response = requests.post(
        STT_SYNC_URL,
        params={
            "folderId": settings.yandex_folder_id,
            "lang": lang,
            "format": "oggopus",
        },
        headers={"Authorization": f"Api-Key {settings.yandex_api_key}"},
        data=audio_bytes,
        timeout=30,
    )
    response.raise_for_status()
    result = response.json().get("result", "").strip()
    if not result:
        raise RuntimeError("Yandex SpeechKit вернул пустой результат распознавания.")
    return result


def rebuild_knowledge_base() -> None:
    global _search_index

    sdk = _get_sdk()
    docs_dir = Path(settings.parsed_docs_dir)
    doc_paths = sorted(docs_dir.glob("*.txt"))
    if not doc_paths:
        raise RuntimeError(
            f"В {docs_dir} нет .txt файлов — сначала запусти парсер: "
            f"python -m app.main --update-kb (он сам вызывает парсер перед этим шагом)."
        )

    _cleanup_old_resources(sdk)

    logger.info("Загружаю %s файлов документации в Yandex Cloud...", len(doc_paths))
    uploaded_files = [sdk.files.upload(str(path)) for path in doc_paths]

    logger.info("Строю поисковый индекс...")
    operation = sdk.search_indexes.create_deferred(uploaded_files, name=SEARCH_INDEX_NAME)
    search_index = operation.wait()
    logger.info("Индекс готов: %s", search_index.id)

    _search_index = search_index
    _save_state({"search_index_id": search_index.id})


def _cleanup_old_resources(sdk: YCloudML) -> None:
    state = _load_state()
    old_index_id = state.get("search_index_id")
    if old_index_id:
        try:
            sdk.search_indexes.get(old_index_id).delete()
        except Exception as exc:  # best-effort — не блокируем пересборку базы
            logger.warning("Не удалось удалить старый индекс %s: %s", old_index_id, exc)


def _get_search_index_id() -> str:
    global _search_index
    if _search_index is not None:
        return _search_index.id

    state = _load_state()
    index_id = state.get("search_index_id")
    if not index_id:
        raise RuntimeError(
            "База знаний ещё не построена. Запусти сначала: python -m app.main --update-kb"
        )
    return index_id


def ask(question: str, previous_response_id: Optional[str] = None) -> Tuple[str, str]:
    client = _get_responses_client()
    search_index_id = _get_search_index_id()

    response = client.responses.create(
        model=_model_uri(),
        instructions=ASSISTANT_INSTRUCTION,
        tools=[{"type": "file_search", "vector_store_ids": [search_index_id]}],
        input=question,
        previous_response_id=previous_response_id,
    )

    answer = response.output_text
    return answer, response.id


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    rebuild_knowledge_base()
    reply, _rid = ask("Как получить список сделок через REST API?")
    print(reply)