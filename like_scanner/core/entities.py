from dataclasses import dataclass
from typing import Optional

@dataclass
class MediaItem:
    index: int
    url: Optional[str] = None
    image_url: str = ""
    saves: int = 0

@dataclass
class ScanResult:
    hit: bool
    next_index: int = 0
    item: Optional[MediaItem] = None
    error: Optional[str] = None
