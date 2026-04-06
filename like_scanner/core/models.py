from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional
from dataclasses import dataclass
from pydantic import BaseModel, Field, validator
from like_scanner.infra.parsers.savee_parser import process_one
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.common.exceptions import WebDriverException

from .constants import LIKES_THRESHOLD


logger = logging.getLogger("like_scanner.models")
if not logger.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)-7s %(name)s ▶ %(message)s"))
    logger.addHandler(_h)
logger.setLevel(logging.DEBUG)


class MediaItem(BaseModel):
    index: int = Field(..., ge=0)
    url: str = Field(..., description="Absolute http(s) media URL")
    saves: int = Field(..., ge=0)
    image_url: str = Field(..., description="Absolute http(s) image CDN URL (thumbnail)")
    scraped_at: datetime = Field(default_factory=datetime.utcnow)

    @validator("url")
    def _url_must_be_http(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("url must start with http:// or https://")
        return v

    def __init__(self, **data):
        super().__init__(**data)
        logger.debug(
            "MediaItem  idx=%-4s saves=%-3s url=%s",
            self.index,
            self.saves,
            self.url[:80] + ("…" if len(self.url) > 80 else ""),
        )


class ScanResult(BaseModel):
    hit: bool
    next_index: int = Field(..., ge=0)
    item: Optional[MediaItem] = None
    error: Optional[str] = None

    @validator("item", always=True)
    def _item_required_on_hit(cls, v, values):
        if values.get("hit") and v is None and not values.get("error"):
            raise ValueError("item must be provided when hit is True")
        return v

    def __init__(self, **data):
        super().__init__(**data)
        if self.error:
            logger.warning("ScanResult ERROR='%s' next_index=%s", self.error, self.next_index)
        else:
            logger.info("ScanResult hit=%s  saves=%s  next_index=%s",
                        self.hit, self.item.saves if self.item else "—", self.next_index)


class ConfigRow(BaseModel):
    index: int = Field(..., ge=0)
    profile_url: str
    platform: str = Field(pattern=r"^(savee|cosmos)$")

    def __init__(self, **data):
        super().__init__(**data)
        logger.debug("ConfigRow  idx=%s  platform=%s  url=%s",
                     self.index, self.platform, self.profile_url)


@dataclass
class SessionTracker:
    driver: Optional[WebDriver] = None
    settings: Optional[ConfigRow] = None
    next_index: int = 0
    fails: int = 0
    def hit(self, step: int = 1) -> None:
        self.next_index += step
        self.fails = 0
        logger.debug("SessionTracker.hit() → next_index=%s fails=%s", self.next_index, self.fails)

    def miss(self, step: int = 1) -> None:
        self.next_index += step
        self.fails += 1
        logger.debug("SessionTracker.miss() → next_index=%s fails=%s", self.next_index, self.fails)

    def to_dict(self) -> dict:
        return {"next_index": self.next_index, "fails": self.fails}
    
    def __init__(self, driver, profile_url, next_index=0):
        self.driver = driver
        self.profile_url = profile_url
        self.last_index = next_index

    def continue_parse(self):
        profile_url = self.profile_url
        driver_type = str(type(self.driver)).lower()
        start_idx = self.last_index
        logger.info(f"▶ Продолжаем парсинг с индекса: {start_idx}")

        try:
            if "cosmos" in driver_type:
                result = parse_cosmos_profile(self.driver, profile_url, start_idx)
            else:
                result = process_one(self.driver, profile_url, start_idx)

            logger.info(f"ДИАГНОСТИКА: Результат парсинга: {result}")

            self.last_index = result.next_index if hasattr(result, "next_index") else start_idx + 1
            return result
        except Exception as e:
            logger.error(f"Ошибка в процессе парсинга: {e}", exc_info=True)
            return ScanResult(hit=False, error=str(e), next_index=start_idx + 1)
