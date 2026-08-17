import logging
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from app.config import settings

logger = logging.getLogger(__name__)

_BLOCKED_EXTENSIONS = (".pdf", ".zip", ".png", ".jpg", ".jpeg", ".svg", ".css", ".js", ".ico")


def _build_driver() -> "webdriver.Chrome":
    options = Options()
    if settings.parser_headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1400,1000")
    options.add_argument("user-agent=Mozilla/5.0 (compatible; Bitrix24DocsBot/1.0)")
    return webdriver.Chrome(options=options)


def _slugify(url: str) -> str:
    path = urlparse(url).path.strip("/")
    slug = re.sub(r"[^a-zA-Z0-9а-яА-Я_-]+", "_", path) or "index"
    return slug[:150]


def _is_crawlable(url: str, base_netloc: str) -> bool:
    parsed = urlparse(url)
    if parsed.netloc != base_netloc:
        return False
    return not any(url.lower().endswith(ext) for ext in _BLOCKED_EXTENSIONS)


def parse_documentation() -> int:
    out_dir = Path(settings.parsed_docs_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    base_url = settings.bitrix_docs_url
    base_netloc = urlparse(base_url).netloc

    driver = _build_driver()
    visited = set()
    to_visit = [base_url]
    saved = 0

    try:
        while to_visit and saved < settings.parser_max_pages:
            url = to_visit.pop(0)
            if url in visited:
                continue
            visited.add(url)

            try:
                driver.get(url)
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
            except (TimeoutException, WebDriverException) as exc:
                logger.warning("Не удалось загрузить %s: %s", url, exc)
                continue

            title = driver.title or url
            body_text = driver.find_element(By.TAG_NAME, "body").text.strip()

            if body_text:
                slug = _slugify(url)
                file_path = out_dir / f"{slug}.txt"
                file_path.write_text(
                    f"URL: {url}\nTITLE: {title}\n\n{body_text}", encoding="utf-8"
                )
                saved += 1
                logger.info("Сохранено (%s/%s): %s", saved, settings.parser_max_pages, url)

            for link in driver.find_elements(By.TAG_NAME, "a"):
                href = link.get_attribute("href")
                if not href:
                    continue
                full_url = urljoin(url, href).split("#")[0]
                if _is_crawlable(full_url, base_netloc) and full_url not in visited:
                    to_visit.append(full_url)

            time.sleep(0.5)
    finally:
        driver.quit()

    logger.info("Парсинг завершён. Сохранено страниц: %s", saved)
    return saved


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parse_documentation()
