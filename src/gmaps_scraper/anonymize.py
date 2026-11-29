"""Anonimisasi nama reviewer.

Pendekatan: HMAC-SHA256 dengan salt rahasia, dipotong ke N karakter.

Kenapa HMAC + salt, bukan hash biasa?
    Nama orang berasal dari ruang yang kecil dan bisa ditebak. Kalau kita
    hanya pakai `sha256("Budi Santoso")`, siapa pun bisa menghitung ulang
    hash dari daftar nama umum dan membuka identitasnya (rainbow table).
    Dengan salt rahasia yang tidak ikut di-commit, hash tidak bisa dibalik
    oleh pihak luar.

Sifat penting: **deterministik**. Nama yang sama selalu menghasilkan ID yang
sama selama salt-nya sama, sehingga satu reviewer tetap bisa dilacak lintas
dataset (mis. dibandingkan dengan dataset lama) tanpa membuka namanya.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata
from typing import Iterable, List

ANON_PREFIX = "R_"


def normalize_name(name: str) -> str:
    """Normalisasi nama sebelum di-hash.

    Tanpa ini, "Budi  Santoso" dan "budi santoso" akan menghasilkan dua ID
    berbeda padahal orangnya sama.
    """
    if not name:
        return ""
    s = unicodedata.normalize("NFKC", name)
    s = s.casefold().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def hash_name(name: str, salt: str, length: int = 8) -> str:
    """Ubah nama menjadi ID anonim stabil, mis. ``R_3f9a1c2b``."""
    norm = normalize_name(name)
    if not norm:
        return f"{ANON_PREFIX}anonymous"
    digest = hmac.new(
        key=salt.encode("utf-8"),
        msg=norm.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()
    return f"{ANON_PREFIX}{digest[:length]}"


# ---------------------------------------------------------------------------
# Penyamaran nama di dalam badan ulasan (opsional, default mati)
# ---------------------------------------------------------------------------

# Gelar/sapaan yang biasanya diikuti nama orang dalam ulasan rumah sakit.
_TITLE_PATTERN = re.compile(
    r"\b(?P<title>dr|drg|dokter|suster|sus|perawat|bidan|prof|ns|apt)\.?\s+"
    r"(?P<name>[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})",
)


def scrub_names_in_text(text: str, extra_names: Iterable[str] = ()) -> str:
    """Ganti nama orang yang terdeteksi di dalam teks dengan placeholder.

    PERINGATAN: heuristik ini sengaja konservatif, tetapi tetap rawan
    false positive/negative. Untuk publikasi ilmiah, tetap lakukan
    pemeriksaan manual pada sampel. Default-nya fitur ini **tidak aktif**.
    """
    if not text:
        return text

    out = _TITLE_PATTERN.sub(lambda m: f"{m.group('title')}. [NAMA]", text)

    for name in extra_names:
        name = (name or "").strip()
        if len(name) < 3:
            continue
        out = re.sub(rf"\b{re.escape(name)}\b", "[NAMA]", out, flags=re.IGNORECASE)

    return out


def collision_report(names: Iterable[str], salt: str, length: int = 8) -> List[str]:
    """Cek apakah ada dua nama berbeda yang menghasilkan hash sama.

    Dipakai di skrip validasi. Kalau daftar hasilnya tidak kosong,
    naikkan ``hash_length`` di config.
    """
    seen: dict[str, str] = {}
    collisions: List[str] = []
    for name in names:
        norm = normalize_name(name)
        if not norm:
            continue
        h = hash_name(name, salt, length)
        if h in seen and seen[h] != norm:
            collisions.append(f"{h}: {seen[h]!r} <-> {norm!r}")
        else:
            seen[h] = norm
    return collisions
