"""Skema data satu ulasan Google Maps.

Skema ini adalah *superset* dari dataset lama (500-an ulasan) yang dipakai di
penelitian sebelumnya, sehingga dataset baru bisa digabung atau dibandingkan
langsung dengan dataset lama.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Urutan kolom output. Diletakkan eksplisit supaya CSV selalu konsisten
# antar-run dan diff di git tetap bersih.
# ---------------------------------------------------------------------------

RAW_COLUMNS: List[str] = [
    "review_id",
    "place_name",
    "platform",
    "reviewer_name",
    "reviewer_is_local_guide",
    "reviewer_review_count",
    "rating",
    "review_text",
    "relative_time",
    "date_estimated",
    "likes",
    "owner_reply",
    "owner_reply_relative_time",
    "review_url",
    "scraped_at",
    "sort_mode",
    "language",
]

# Versi anonim: `reviewer_name` diganti `reviewer_id` (hash stabil).
ANON_COLUMNS: List[str] = [
    "review_id",
    "place_name",
    "platform",
    "reviewer_id",
    "reviewer_is_local_guide",
    "reviewer_review_count",
    "rating",
    "review_text",
    "relative_time",
    "date_estimated",
    "likes",
    "owner_reply",
    "owner_reply_relative_time",
    "scraped_at",
    "sort_mode",
    "language",
]


@dataclass
class Review:
    """Satu kartu ulasan."""

    review_id: str
    rating: Optional[int] = None
    review_text: str = ""
    reviewer_name: str = ""
    reviewer_is_local_guide: bool = False
    reviewer_review_count: Optional[int] = None
    relative_time: str = ""
    date_estimated: Optional[date] = None
    likes: int = 0
    owner_reply: str = ""
    owner_reply_relative_time: str = ""
    review_url: str = ""
    place_name: str = ""
    platform: str = "google_maps"
    scraped_at: Optional[datetime] = None
    sort_mode: str = ""
    language: str = ""

    # -- helper -------------------------------------------------------------

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if isinstance(d.get("date_estimated"), date):
            d["date_estimated"] = d["date_estimated"].isoformat()
        if isinstance(d.get("scraped_at"), datetime):
            d["scraped_at"] = d["scraped_at"].isoformat(timespec="seconds")
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Review":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in d.items() if k in known}

        de = clean.get("date_estimated")
        if isinstance(de, str) and de:
            try:
                clean["date_estimated"] = date.fromisoformat(de)
            except ValueError:
                clean["date_estimated"] = None

        sa = clean.get("scraped_at")
        if isinstance(sa, str) and sa:
            try:
                clean["scraped_at"] = datetime.fromisoformat(sa)
            except ValueError:
                clean["scraped_at"] = None

        return cls(**clean)

    @property
    def has_text(self) -> bool:
        return bool(self.review_text and self.review_text.strip())
