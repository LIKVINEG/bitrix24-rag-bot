import logging
from qdrant_client import QdrantClient

logger = logging.getLogger(__name__)

try:
    from app.yandex_assistant import get_embedding
except ImportError:
    from app.yandex_assistant import YandexAIHandler
    _ai_handler = YandexAIHandler()
    
    def get_embedding(text: str):
        if hasattr(_ai_handler, "get_embedding"):
            return _ai_handler.get_embedding(text)
        elif hasattr(_ai_handler, "get_embeddings"):
            return _ai_handler.get_embeddings(text)
        raise AttributeError("В YandexAIHandler не найден метод получения эмбеддинга")


class BitrixRAGSearcher:
    def __init__(
        self, path: str = "data/qdrant_db", collection_name: str = "bitrix24_docs"
    ):
        self.client = QdrantClient(path=path)
        self.collection_name = collection_name

    def search_context(self, query: str, top_k: int = 3) -> str:
        try:
            if hasattr(self.client, "collection_exists"):
                if not self.client.collection_exists(self.collection_name):
                    logger.warning(f"Коллекция '{self.collection_name}' ещё не создана.")
                    return ""

            query_vector = get_embedding(query)
            if not query_vector:
                return ""

            if hasattr(self.client, "query_points"):
                response = self.client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    limit=top_k,
                )
                hits = response.points
            elif hasattr(self.client, "search"):
                hits = self.client.search(
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    limit=top_k,
                )
            else:
                hits = []

            if not hits:
                return ""

            contexts = []
            for hit in hits:
                payload = hit.payload or {}
                title = payload.get("title", "")
                text = payload.get("text", payload.get("content", ""))
                url = payload.get("url", "")

                context_chunk = f"Заголовок: {title}\nСодержание: {text}\nСсылка: {url}"
                contexts.append(context_chunk)

            return "\n\n---\n\n".join(contexts)

        except Exception as e:
            logger.exception(f"Ошибка векторного поиска: {e}")
            return ""