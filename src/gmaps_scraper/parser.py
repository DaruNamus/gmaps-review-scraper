"""Parsing kartu ulasan Google Maps.

Modul ini sengaja dibuat **murni** (tidak menyentuh browser sama sekali):
masukannya string HTML, keluarannya objek :class:`Review`. Dengan begitu
seluruh logika ekstraksi bisa diuji offline memakai fixture HTML, tanpa
perlu membuka Google Maps.

Google rutin mengganti nama class CSS-nya. Karena itu setiap field punya
**daftar selector kandidat** yang dicoba berurutan, ditambah strategi
berbasis atribut semantik (``aria-label``, ``role``, ``data-*``) yang jauh
lebih awet daripada nama class acak seperti ``.jftiEf``.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

from bs4 import BeautifulSoup, Tag

from .models import Review

# ---------------------------------------------------------------------------
# Daftar selector kandidat (urut dari yang paling spesifik/awet)
# ---------------------------------------------------------------------------

SELECTORS: Dict[str, List[str]] = {
    # Kartu ulasan
    "review_card": [
        "div[data-review-id][jsaction]",
        "div.jftiEf",
        "div.jJc9Ad",
        "div[data-review-id]",
    ],
    # Nama reviewer
    "reviewer_name": [
        "div.d4r55",
        "button[jsaction*='reviewerLink'] div.d4r55",
        "div.WNxzHc div",
        "div.TSUbDb a",
    ],
    # Info tambahan reviewer ("Local Guide · 120 ulasan")
    "reviewer_meta": [
        "div.RfnDt",
        "div.WNxzHc span",
    ],
    # Bintang (aria-label)
    "rating": [
        "span.kvMYJc",
        "span[role='img'][aria-label]",
        "span.fzvQIb",  # format teks "4/5" pada beberapa lokal
    ],
    # Waktu relatif
    "relative_time": [
        "span.rsqaWe",
        "span.xRkPPb",
        "span.dehysf",
    ],
    # Isi ulasan
    "review_text": [
        "span.wiI7pd",
        "div.MyEned span",
        "div.Jtu6Td span",
    ],
    # Tombol "Lainnya" / "See more"
    "expand_button": [
        "button.w8nwRe",
        "button[aria-label='Lihat lainnya']",
        "button[aria-label='See more']",
        "button[jsaction*='review.expandReview']",
    ],
    # Jumlah suka
    "likes": [
        "button[jsaction*='thumbsUp'] span",
        "span.pkWtMe",
        "button.GBkF3d span",
    ],
    # Balasan pemilik
    "owner_reply_block": [
        "div.CDe7pd",
        "div.wiI7pd + div.CDe7pd",
    ],
    "owner_reply_text": [
        "div.wiI7pd",
        "span.wiI7pd",
    ],
    "owner_reply_time": [
        "span.DZSIDd",
        "span.rsqaWe",
    ],
    # Kontainer daftar ulasan yang bisa di-scroll
    "scroll_container": [
        "div.m6QErb.DxyBCb.kA9KIf.dS8AEf",
        "div[role='main'] div.m6QErb[tabindex='-1']",
        "div.m6QErb-qJTHM-gk6SMd",
        "div.m6QErb[aria-label]",
    ],
    # Tombol pengurutan
    "sort_button": [
        "button[data-value='Sort']",
        "button[aria-label='Urutkan ulasan']",
        "button[aria-label='Sort reviews']",
        "button[jsaction*='sortBy']",
    ],
    "sort_menu_item": [
        "div[role='menuitemradio']",
        "li[role='menuitemradio']",
    ],
    # Tab "Ulasan" di panel tempat
    "reviews_tab": [
        "button[role='tab'][aria-label*='Ulasan']",
        "button[role='tab'][aria-label*='Reviews']",
        "button[jsaction*='pane.rating.moreReviews']",
    ],
}

# Urutan pilihan pada menu sort Google Maps (indeks menu item).
SORT_INDEX = {
    "relevant": 0,
    "newest": 1,
    "highest": 2,
    "lowest": 3,
}


# ---------------------------------------------------------------------------
# Utilitas kecil
# ---------------------------------------------------------------------------


def _first(node: Tag, keys: Sequence[str]) -> Optional[Tag]:
    """Kembalikan elemen pertama yang cocok dari daftar selector kandidat."""
    for sel in keys:
        found = node.select_one(sel)
        if found is not None:
            return found
    return None


def clean_text(text: Optional[str]) -> str:
    """Rapikan whitespace tanpa mengubah isi kalimat.

    Sengaja **tidak** menghapus emoji, tanda baca, atau mengubah huruf besar/
    kecil — itu tugas tahap preprocessing di pipeline analisis, bukan scraper.
    Scraper harus menyimpan data seapa-adanya mungkin.
    """
    if not text:
        return ""
    s = text.replace(" ", " ").replace("​", "")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


# ---------------------------------------------------------------------------
# Rating
# ---------------------------------------------------------------------------

_RATING_PATTERNS = [
    re.compile(r"(\d+([.,]\d+)?)\s*(?:bintang|stars?|star)", re.IGNORECASE),
    re.compile(r"(?:bintang|stars?|rated)\s*(\d+([.,]\d+)?)", re.IGNORECASE),
    re.compile(r"^\s*(\d+([.,]\d+)?)\s*/\s*5\s*$"),
    re.compile(r"(\d+([.,]\d+)?)\s*(?:dari|out of)\s*5", re.IGNORECASE),
]


def parse_rating(raw: Optional[str]) -> Optional[int]:
    """Ambil angka bintang dari aria-label atau teks.

    Menangani beragam format lokal:
        "Bintang 5"          -> 5      (id)
        "5 bintang"          -> 5      (id)
        "4.0 stars"          -> 4      (en)
        "Rated 3.0 out of 5" -> 3      (en, aksesibilitas)
        "4/5"                -> 4      (format ringkas)
    """
    if not raw:
        return None
    text = raw.strip()
    for pat in _RATING_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                val = float(m.group(1).replace(",", "."))
            except ValueError:
                continue
            if 1 <= val <= 5:
                return int(round(val))
    # Terakhir: hitung jumlah ikon bintang terisi kalau hanya ada angka polos.
    m = re.fullmatch(r"\s*([1-5])\s*", text)
    if m:
        return int(m.group(1))
    return None


def count_filled_stars(node: Tag) -> Optional[int]:
    """Cadangan: hitung elemen ikon bintang yang terisi.

    Dipakai kalau ``aria-label`` hilang (pernah terjadi pada beberapa
    varian A/B test Google).
    """
    filled = node.select("span.hCCjke.vzX5Ic, span.elGi1d")
    if filled:
        n = len(filled)
        return n if 1 <= n <= 5 else None
    return None


# ---------------------------------------------------------------------------
# Waktu relatif -> perkiraan tanggal absolut
# ---------------------------------------------------------------------------

# Rata-rata panjang satuan waktu dalam hari.
_UNIT_DAYS = {
    "detik": 1 / 86400,
    "second": 1 / 86400,
    "seconds": 1 / 86400,
    "menit": 1 / 1440,
    "minute": 1 / 1440,
    "minutes": 1 / 1440,
    "jam": 1 / 24,
    "hour": 1 / 24,
    "hours": 1 / 24,
    "hari": 1.0,
    "day": 1.0,
    "days": 1.0,
    "minggu": 7.0,
    "week": 7.0,
    "weeks": 7.0,
    "bulan": 30.44,
    "month": 30.44,
    "months": 30.44,
    "tahun": 365.25,
    "year": 365.25,
    "years": 365.25,
}

# "sebulan lalu", "setahun lalu" -> jumlahnya 1
_SE_PREFIX = re.compile(
    r"\bse(detik|menit|jam|hari|minggu|bulan|tahun)\b", re.IGNORECASE
)

_REL_PATTERN = re.compile(
    r"(?P<qty>\d+|a|an|satu|se)?\s*"
    r"(?P<unit>detik|menit|jam|hari|minggu|bulan|tahun|"
    r"seconds?|minutes?|hours?|days?|weeks?|months?|years?)"
    r"(?:\s+(?:yang\s+)?lalu|\s+ago)?",
    re.IGNORECASE,
)

_JUST_NOW = re.compile(r"baru\s*saja|just\s*now|sekarang", re.IGNORECASE)


def parse_relative_time(
    raw: Optional[str], reference: Optional[datetime] = None
) -> Optional[date]:
    """Ubah "2 bulan lalu" menjadi perkiraan tanggal.

    PENTING — batasan metodologis: Google Maps hanya menampilkan waktu
    relatif yang sudah dibulatkan, jadi hasilnya adalah **perkiraan**, bukan
    tanggal pasti. "2 bulan lalu" bisa berarti 46 sampai 75 hari lalu.
    Gunakan kolom ini untuk analisis tren kasar (per kuartal/tahun), bukan
    untuk klaim tanggal yang presisi. Teks aslinya tetap disimpan di kolom
    ``relative_time`` supaya bisa diaudit.
    """
    if not raw:
        return None

    ref = reference or datetime.now()
    text = raw.strip().lower()
    text = re.sub(r"^diedit\s+", "", text)   # "Diedit 2 bulan lalu"
    text = re.sub(r"^edited\s+", "", text)

    if _JUST_NOW.search(text):
        return ref.date()

    # Normalisasi "sebulan" -> "1 bulan"
    text = _SE_PREFIX.sub(lambda m: f"1 {m.group(1)}", text)

    m = _REL_PATTERN.search(text)
    if not m:
        return None

    qty_raw = (m.group("qty") or "1").strip().lower()
    if qty_raw in ("a", "an", "satu", "se", ""):
        qty = 1.0
    else:
        try:
            qty = float(qty_raw)
        except ValueError:
            qty = 1.0

    unit = m.group("unit").lower()
    days = _UNIT_DAYS.get(unit)
    if days is None:
        # Bentuk jamak bahasa Inggris yang belum tercakup.
        days = _UNIT_DAYS.get(unit.rstrip("s"))
    if days is None:
        return None

    return (ref - timedelta(days=qty * days)).date()


def is_edited(raw: Optional[str]) -> bool:
    """Apakah ulasan ini pernah diedit ("Diedit 2 bulan lalu")."""
    return bool(raw) and bool(re.match(r"^\s*(diedit|edited)\b", raw, re.IGNORECASE))


# ---------------------------------------------------------------------------
# Jumlah suka & meta reviewer
# ---------------------------------------------------------------------------


def parse_likes(raw: Optional[str]) -> int:
    """Ambil jumlah suka. "Suka 12" / "12" / "Helpful" -> 12 / 12 / 0."""
    if not raw:
        return 0
    m = re.search(r"(\d[\d.,]*)", raw)
    if not m:
        return 0
    digits = re.sub(r"[.,]", "", m.group(1))
    try:
        return int(digits)
    except ValueError:
        return 0


def parse_reviewer_meta(raw: Optional[str]) -> Dict[str, Any]:
    """Parse "Local Guide · 120 ulasan · 45 foto"."""
    out: Dict[str, Any] = {"is_local_guide": False, "review_count": None}
    if not raw:
        return out

    out["is_local_guide"] = bool(re.search(r"local\s*guide", raw, re.IGNORECASE))

    m = re.search(r"(\d[\d.,]*)\s*(?:ulasan|reviews?|review)", raw, re.IGNORECASE)
    if m:
        try:
            out["review_count"] = int(re.sub(r"[.,]", "", m.group(1)))
        except ValueError:
            pass
    return out


# ---------------------------------------------------------------------------
# ID ulasan
# ---------------------------------------------------------------------------


def make_fallback_id(
    reviewer_name: str, review_text: str, relative_time: str, place_slug: str = ""
) -> str:
    """ID cadangan kalau atribut ``data-review-id`` tidak ada.

    Deterministik, sehingga dedup tetap bekerja lintas run dan lintas resume.
    """
    basis = "|".join(
        [
            place_slug,
            (reviewer_name or "").strip().casefold(),
            (review_text or "").strip()[:200],
            (relative_time or "").strip().casefold(),
        ]
    )
    return "fb_" + hashlib.sha1(basis.encode("utf-8")).hexdigest()[:20]


# ---------------------------------------------------------------------------
# Parser kartu ulasan
# ---------------------------------------------------------------------------


def parse_review_card(
    html: str,
    *,
    place_name: str = "",
    place_slug: str = "",
    sort_mode: str = "",
    language: str = "",
    scraped_at: Optional[datetime] = None,
    reference_time: Optional[datetime] = None,
) -> Optional[Review]:
    """Ubah HTML satu kartu ulasan menjadi :class:`Review`.

    Mengembalikan ``None`` kalau elemen tidak terlihat seperti kartu ulasan
    sama sekali (mis. placeholder kosong saat lazy-loading).
    """
    soup = BeautifulSoup(html, "lxml")
    card = _first(soup, SELECTORS["review_card"]) or soup.find(True)
    if card is None:
        return None

    ref = reference_time or scraped_at or datetime.now()

    # -- nama reviewer ------------------------------------------------------
    name_el = _first(card, SELECTORS["reviewer_name"])
    reviewer_name = clean_text(name_el.get_text()) if name_el else ""

    # -- meta reviewer ------------------------------------------------------
    meta_el = _first(card, SELECTORS["reviewer_meta"])
    meta = parse_reviewer_meta(clean_text(meta_el.get_text()) if meta_el else "")

    # -- rating -------------------------------------------------------------
    rating = None
    rating_el = _first(card, SELECTORS["rating"])
    if rating_el is not None:
        rating = parse_rating(rating_el.get("aria-label") or rating_el.get_text())
    if rating is None:
        rating = count_filled_stars(card)

    # -- waktu relatif ------------------------------------------------------
    time_el = _first(card, SELECTORS["relative_time"])
    relative_time = clean_text(time_el.get_text()) if time_el else ""

    # -- balasan pemilik ----------------------------------------------------
    owner_reply = ""
    owner_reply_time = ""
    reply_block = _first(card, SELECTORS["owner_reply_block"])
    if reply_block is not None:
        rt = _first(reply_block, SELECTORS["owner_reply_text"])
        owner_reply = clean_text(rt.get_text()) if rt else ""
        rtime = _first(reply_block, SELECTORS["owner_reply_time"])
        owner_reply_time = clean_text(rtime.get_text()) if rtime else ""
        # Lepas blok balasan supaya teksnya tidak ikut terbaca sebagai
        # isi ulasan pelanggan.
        reply_block.decompose()

    # -- isi ulasan ---------------------------------------------------------
    text_el = _first(card, SELECTORS["review_text"])
    review_text = clean_text(text_el.get_text()) if text_el else ""

    # -- jumlah suka --------------------------------------------------------
    likes_el = _first(card, SELECTORS["likes"])
    likes = parse_likes(clean_text(likes_el.get_text()) if likes_el else "")

    # -- id -----------------------------------------------------------------
    review_id = card.get("data-review-id") or ""
    if not review_id:
        review_id = make_fallback_id(
            reviewer_name, review_text, relative_time, place_slug
        )

    # Kartu tanpa nama, tanpa rating, dan tanpa teks = bukan ulasan.
    if not reviewer_name and rating is None and not review_text:
        return None

    return Review(
        review_id=review_id,
        rating=rating,
        review_text=review_text,
        reviewer_name=reviewer_name,
        reviewer_is_local_guide=meta["is_local_guide"],
        reviewer_review_count=meta["review_count"],
        relative_time=relative_time,
        date_estimated=parse_relative_time(relative_time, ref),
        likes=likes,
        owner_reply=owner_reply,
        owner_reply_relative_time=owner_reply_time,
        review_url=(
            f"https://www.google.com/maps/reviews/data=!3m1!1e1!4m1!1s{review_id}"
            if review_id and not review_id.startswith("fb_")
            else ""
        ),
        place_name=place_name,
        scraped_at=scraped_at or ref,
        sort_mode=sort_mode,
        language=language,
    )
