"""Pemuatan konfigurasi berlapis: default -> config.yaml -> argumen CLI."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

DEFAULTS: Dict[str, Any] = {
    "target": {
        "url": "",
        "place_name": "",
        "slug": "reviews",
    },
    "scrape": {
        "target_reviews": 2000,
        "sort": "newest",
        "language": "id",
        "headless": False,
        "expand_text": True,
        "include_owner_reply": True,
        "storage_state_path": "",
    },
    "timing": {
        "scroll_delay_min": 0.6,
        "scroll_delay_max": 1.4,
        "long_pause_every": 25,
        "long_pause_seconds": 4.0,
        "page_timeout": 60,
        "max_stale_scrolls": 12,
    },
    "output": {
        "raw_dir": "data/raw",
        "processed_dir": "data/processed",
        "checkpoint_dir": "data/checkpoints",
        "extra_formats": ["xlsx"],
    },
    "privacy": {
        "anonymize": True,
        "hash_length": 8,
        "hash_salt": "ganti-dengan-salt-rahasiamu",
        "scrub_names_in_text": False,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        elif v is not None:
            out[k] = v
    return out


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    """Muat config.yaml kalau ada, gabungkan di atas nilai default."""
    cfg = copy.deepcopy(DEFAULTS)
    if path is None:
        return cfg

    path = Path(path)
    if not path.exists():
        return cfg

    with path.open("r", encoding="utf-8") as fh:
        user_cfg = yaml.safe_load(fh) or {}
    return _deep_merge(cfg, user_cfg)


def slugify(text: str) -> str:
    import re
    import unicodedata

    s = unicodedata.normalize("NFKD", text or "")
    s = s.encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "reviews"


# ---------------------------------------------------------------------------
# Pembuatan salt
# ---------------------------------------------------------------------------


def generate_salt(nbytes: int = 24) -> str:
    """Buat salt acak yang aman secara kriptografis.

    Memakai :mod:`secrets`, bukan :mod:`random`. Modul ``random`` dirancang
    untuk simulasi dan hasilnya bisa ditebak kalau seseorang tahu seed-nya —
    tidak layak untuk apa pun yang berhubungan dengan privasi.

    24 byte menghasilkan sekitar 32 karakter. Jauh lebih dari cukup: menebaknya
    secara paksa membutuhkan waktu lebih lama daripada usia alam semesta.
    """
    import secrets

    return secrets.token_urlsafe(nbytes)


def write_salt_to_config(path: Path, salt: str) -> None:
    """Tulis salt ke config.yaml **tanpa menghapus komentar di dalamnya**.

    Sengaja memakai penggantian baris pada teks mentah, bukan
    ``yaml.safe_dump``. Kalau file di-dump ulang oleh PyYAML, seluruh komentar
    penjelasan di config akan hilang — padahal komentar itulah yang membuat
    file ini bisa dipahami tanpa membuka dokumentasi.
    """
    import re

    path = Path(path)
    text = path.read_text(encoding="utf-8")
    # Tanda kutip ganda dipakai karena token_urlsafe bisa memuat '-' dan '_'.
    replacement = f'  hash_salt: "{salt}"'

    new_text, n = re.subn(
        r"^\s*hash_salt\s*:.*$", replacement, text, count=1, flags=re.MULTILINE
    )
    if n == 0:
        # Kunci belum ada (config hasil editan manual) — tambahkan di bagian privacy.
        if re.search(r"^privacy\s*:", text, flags=re.MULTILINE):
            new_text = re.sub(
                r"^(privacy\s*:.*)$",
                r"\1\n" + replacement,
                text,
                count=1,
                flags=re.MULTILINE,
            )
        else:
            new_text = text.rstrip() + f"\n\nprivacy:\n{replacement}\n"

    path.write_text(new_text, encoding="utf-8")


def validate(cfg: Dict[str, Any]) -> List[str]:
    """Kembalikan daftar masalah konfigurasi (kosong = aman)."""
    problems: List[str] = []

    url = cfg["target"].get("url", "")
    if not url:
        problems.append("target.url kosong — isi URL Google Maps.")
    elif "google." not in url or "/maps/" not in url:
        problems.append(f"target.url tidak terlihat seperti URL Google Maps: {url!r}")

    sort = cfg["scrape"].get("sort")
    if sort not in ("newest", "relevant", "highest", "lowest"):
        problems.append(
            f"scrape.sort harus salah satu dari newest/relevant/highest/lowest, "
            f"bukan {sort!r}"
        )

    n = cfg["scrape"].get("target_reviews")
    if not isinstance(n, int) or n < 0:
        problems.append("scrape.target_reviews harus bilangan bulat >= 0.")

    if cfg["privacy"].get("anonymize"):
        salt = cfg["privacy"].get("hash_salt", "")
        if not salt or salt == DEFAULTS["privacy"]["hash_salt"]:
            problems.append(
                "privacy.hash_salt masih memakai nilai contoh.\n"
                "      Perbaiki dengan satu perintah:  python run.py --generate-salt\n"
                "      (salt acak akan dibuat dan langsung disimpan ke config.yaml)"
            )
        if not isinstance(cfg["privacy"].get("hash_length"), int):
            problems.append("privacy.hash_length harus bilangan bulat.")

    return problems
