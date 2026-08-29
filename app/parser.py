import time
import os
import uuid
import logging
import re
from collections import deque
from urllib.parse import urljoin, urlparse, urldefrag

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

from app.config import settings
from app.yandex_assistant import YandexAIHandler

logger = logging.getLogger(__name__)

HASH_FILE = "data/kb_hashes.json"
COLLECTION_NAME = "bitrix24_docs"


def chunk_text_with_overlap(text: str, chunk_size: int = 700, overlap: int = 150) -> list:
    chunks = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = start + chunk_size
        chunks.append(text[start:end])

        if end >= text_len:
            break

        start = end - overlap

    return chunks


def clean_html_content(soup: BeautifulSoup) -> str:
    main_content = soup.find("main") or soup.find("article") or soup.find("body")

    if not main_content:
        return ""

    content_copy = BeautifulSoup(str(main_content), "html.parser")

    for tag in content_copy.find_all(
        ["nav", "header", "footer", "script", "style", "aside", "form"]
    ):
        tag.decompose()

    for tag in content_copy.find_all(
        class_=lambda c: c and any(
            x in str(c).lower()
            for x in ["sidebar", "menu", "toc", "navigation", "breadcrumb"]
        )
    ):
        tag.decompose()

    return content_copy.get_text(separator=" ", strip=True)


def _normalise_path(path: str) -> str:
    """Нормализует путь без попыток угадывать содержимое URL."""

    path = re.sub(r"/{2,}", "/", path)

    while path.startswith("/api-reference/api-reference/"):
        path = path[len("/api-reference"):]

    return path


def resolve_url(href: str, current_page_url: str, target_domain: str) -> str:
    if not href:
        return ""

    href = href.strip()

    if href.startswith((
        "javascript:",
        "mailto:",
        "tel:",
        "#",
        "data:",
    )):
        return ""

    href = href.split("#", 1)[0].split("?", 1)[0].strip()

    if not href:
        return ""

    current = urlparse(current_page_url)

    if href.startswith(("http://", "https://")):
        parsed = urlparse(href)

        if parsed.netloc != target_domain:
            return ""

        if not parsed.path.startswith("/api-reference/"):
            return ""

        return f"https://{target_domain}{parsed.path}"

    if href.startswith("/"):
        path = href

    else:
        if href.startswith("api-reference/"):
            path = "/" + href
        else:
            path = urljoin(current.path, href)

    from posixpath import normpath

    path = "/" + normpath(path).lstrip("/")

    if not path.startswith("/api-reference/"):
        return ""

    return f"{current.scheme}://{target_domain}{path}"


def _is_404_page(title: str, soup: BeautifulSoup) -> bool:
    title_lower = (title or "").lower()

    if "такой страницы не существует" in title_lower:
        return True

    if "404" in title_lower:
        return True

    text = soup.get_text(" ", strip=True).lower()[:5000]
    return "такой страницы не существует" in text


def build_knowledge_base():
    logging.basicConfig(level=logging.INFO)
    logger.info("Полный сброс и перезапуск парсера...")

    if os.path.exists(HASH_FILE):
        os.remove(HASH_FILE)

    ai_handler = YandexAIHandler()
    client = QdrantClient(path="data/qdrant_db")

    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=256, distance=Distance.COSINE),
    )

    options = Options()
    if settings.parser_headless:
        options.add_argument("--headless=new")
    options.add_argument("--blink-settings=imagesEnabled=false")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)

    base_url = settings.bitrix_docs_url.rstrip("/")
    base_parsed = urlparse(base_url)
    domain = base_parsed.netloc

    queue = deque([
        f"{base_url}/api-reference/index.html",
        f"{base_url}/api-reference/tasks/index.html",
        f"{base_url}/api-reference/user/index.html",
        f"{base_url}/api-reference/crm/index.html",
        f"{base_url}/api-reference/scopes/index.html",
        f"{base_url}/api-reference/scopes/permissions.html",
    ])

    queued = set(queue)
    visited = set()
    processed_count = 0
    unlimited = settings.parser_max_pages <= 0
    max_pages = None if unlimited else settings.parser_max_pages

    logger.info(
        "Старт глубокого обхода. Лимит: %s страниц.",
        "без ограничения" if unlimited else max_pages,
    )

    try:
        while queue and (unlimited or processed_count < max_pages):
            url = queue.popleft()

            if url in visited:
                continue

            visited.add(url)

            try:
                driver.get(url)
                time.sleep(1.2)
            except Exception as e:
                logger.warning(f"Ошибка загрузки {url}: {e}")
                continue

            soup = BeautifulSoup(driver.page_source, "html.parser")

            title_tag = soup.find("title")
            title = (
                title_tag.get_text(strip=True)
                if title_tag
                else "Документация Bitrix24"
            )

            h1_tag = soup.find("h1")
            method_name = (
                h1_tag.get_text(" ", strip=True)
                if h1_tag
                else title
            )

            if _is_404_page(title, soup):
                logger.info(f"[404] Пропуск несуществующей страницы: {url}")
                continue

            raw_hrefs = driver.execute_script(
                "return Array.from(document.querySelectorAll('a[href]'))"
                ".map(a => a.getAttribute('href'))"
            ) or []

            added_links = 0

            for href in raw_hrefs:
                clean_link = resolve_url(href, url, domain)

                if not clean_link:
                    continue

                if clean_link in visited or clean_link in queued:
                    continue

                queued.add(clean_link)
                queue.append(clean_link)
                added_links += 1

            clean_text = clean_html_content(soup)

            if not clean_text or len(clean_text) < 50:
                continue

            processed_count += 1

            logger.info(
                "[%s/%s] Новых ссылок: %s (В очереди: %s). Имя: '%s' | URL: %s",
                processed_count, "∞" if unlimited else max_pages,
                added_links, len(queue), method_name, url,
            )

            chunks = chunk_text_with_overlap(
                clean_text,
                chunk_size=700,
                overlap=150,
            )

            points = []

            for chunk in chunks:
                if len(chunk) < 50:
                    continue

                chunk_with_meta = (
                    f"Раздел: {method_name}\n"
                    f"Ссылка: {url}\n"
                    f"Текст: {chunk}"
                )

                vector = ai_handler.get_embedding(
                    chunk_with_meta,
                    "doc",
                )

                if vector:
                    points.append(
                        PointStruct(
                            id=str(uuid.uuid4()),
                            vector=vector,
                            payload={
                                "text": chunk,
                                "url": url,
                                "title": title,
                                "method": method_name,
                            },
                        )
                    )

            if points:
                client.upsert(
                    collection_name=COLLECTION_NAME,
                    points=points,
                )

    finally:
        driver.quit()

    logger.info(
        f"Парсинг успешно завершен! Обработано страниц: {processed_count}"
    )