import logging
import requests
from app.config import settings

logger = logging.getLogger(__name__)

class YandexAIHandler:
    def __init__(self):
        self.folder_id = settings.yandex_folder_id
        self.api_key = settings.yandex_api_key

    def get_embedding(self, text: str, text_type: str = "query"):
        # text_type: "query" или "doc"
        url = "https://llm.api.cloud.yandex.net/foundationModels/v1/textEmbedding"
        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "x-folder-id": self.folder_id,
            "Content-Type": "application/json"
        }
        data = {
            "modelUri": f"emb://{self.folder_id}/text-search-{text_type}/latest",
            "text": text
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=10)
            response.raise_for_status()
            return response.json().get("embedding")
        except Exception as e:
            logger.error(f"Ошибка получения эмбеддинга: {e}")
            return None

    def get_answer(self, user_question: str, context_data: str = "") -> str:
        if context_data == "НЕДОСТАТОЧНО_ИНФОРМАЦИИ" or not context_data.strip():
            return "К сожалению, в базе знаний нет информации по этому вопросу. Уточните запрос или обратитесь к документации."

        headers = {
            "Authorization": f"Api-Key {self.api_key}",
            "x-folder-id": self.folder_id,
            "Content-Type": "application/json"
        }

        system_prompt = (
            "Ты — ассистент по документации API Bitrix24. "
            "Отвечай на вопрос пользователя развернуто и понятно, используя ТОЛЬКО предоставленный ниже КОНТЕКСТ.\n"
            "В конце своего ответа ОБЯЗАТЕЛЬНО укажи ссылку на первоисточник из контекста в формате: 'Источник: <URL>'.\n\n"
            f"КОНТЕКСТ:\n{context_data}"
        )

        data = {
            "modelUri": f"gpt://{self.folder_id}/yandexgpt/latest",
            "completionOptions": {
                "stream": False,
                "temperature": 0.2,
                "maxTokens": "1000"
            },
            "messages": [
                {"role": "system", "text": system_prompt},
                {"role": "user", "text": user_question}
            ]
        }

        try:
            response = requests.post(
                "https://llm.api.cloud.yandex.net/foundationModels/v1/completion",
                headers=headers,
                json=data,
                timeout=15
            )
            response.raise_for_status()
            return response.json()["result"]["alternatives"][0]["message"]["text"]
        except Exception as e:
            logger.error(f"Ошибка генерации ответа Yandex GPT: {e}")
            return "Произошла ошибка при генерации ответа."


def transcribe_voice(audio_bytes: bytes) -> str:
    url = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
    headers = {
        "Authorization": f"Api-Key {settings.yandex_api_key}"
    }
    
    try:
        response = requests.post(url, headers=headers, data=audio_bytes, timeout=15)
        response.raise_for_status()
        return response.json().get("result", "")
    except Exception as e:
        logger.error(f"Ошибка распознавания речи: {e}")
        raise RuntimeError("Не удалось распознать голосовое сообщение.")