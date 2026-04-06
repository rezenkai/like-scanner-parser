import logging
import time
import re
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from like_scanner.core.entities import ScanResult, MediaItem
from like_scanner.infra.drivers.savee_driver import parse_savee_profile

logger = logging.getLogger(__name__)


def process_one(driver, profile_url: str, index: int = 0) -> ScanResult:
    try:
        logger.info(f"🔁 Парсинг карточки с индекса: {index}")

        # Получаем card, где теперь есть и post_url, и image_url!
        card = parse_savee_profile(driver, profile_url, min_likes=25, index=index)

        if not card or not card.get("post_url"):
            return ScanResult(hit=False, error="Не удалось получить ссылку на пост", next_index=index + 1)

        post_url = card["post_url"]
        image_url = card.get("image_url", "")
        saves_count = card.get("saves", 0)

        logger.info(f"Открыт пост: {post_url}")
        logger.info(f"[LIKES] Найдено сохранений: {saves_count}")

        is_hit = saves_count >= 25
        item = MediaItem(index=index, url=post_url, image_url=image_url, saves=saves_count)
        return ScanResult(hit=is_hit, item=item, next_index=index + 1)

    except Exception as e:
        logger.error(f"Ошибка в process_one: {e}", exc_info=True)
        return ScanResult(hit=False, error=str(e), next_index=index + 1)
