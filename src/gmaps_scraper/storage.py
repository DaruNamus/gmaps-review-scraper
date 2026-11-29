"""Penyimpanan hasil: checkpoint JSONL, CSV mentah, dan CSV anonim.

Strategi tahan-putus:
    Setiap ulasan langsung ditulis ke file **JSONL checkpoint** (satu baris
    satu ulasan) begitu diterima. Kalau proses mati di tengah jalan — internet
    putus, laptop mati, CAPTCHA — tidak ada data yang hilang, dan run
    berikutnya dengan ``--resume`` melanjutkan dari titik terakhir.

    CSV/XLSX baru ditulis di akhir, hasil dari checkpoint. Jadi CSV selalu
    dalam keadaan konsisten, tidak pernah setengah jadi.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Set

from .anonymize import hash_name, scrub_names_in_text
from .models import ANON_COLUMNS, RAW_COLUMNS, Review


# ---------------------------------------------------------------------------
# Checkpoint JSONL
# ---------------------------------------------------------------------------


class CheckpointWriter:
    """Penulis JSONL yang di-flush setiap baris (append-only)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = None

    def __enter__(self) -> "CheckpointWriter":
        self._fh = self.path.open("a", encoding="utf-8")
        return self

    def __exit__(self, *exc) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None

    def write(self, review: Review) -> None:
        if self._fh is None:
            raise RuntimeError("CheckpointWriter dipakai di luar context manager")
        self._fh.write(json.dumps(review.to_dict(), ensure_ascii=False) + "\n")
        # flush + fsync ringan: cukup flush supaya isi tidak hilang saat
        # proses dimatikan paksa (Ctrl+C).
        self._fh.flush()


def read_checkpoint(path: Path) -> List[Review]:
    """Baca semua ulasan dari checkpoint, lewati baris rusak."""
    path = Path(path)
    if not path.exists():
        return []

    out: List[Review] = []
    with path.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(Review.from_dict(json.loads(line)))
            except (json.JSONDecodeError, TypeError) as exc:
                # Baris terakhir bisa saja terpotong kalau proses mati di
                # tengah penulisan. Itu wajar — lewati saja.
                print(f"  ! checkpoint baris {line_no} rusak, dilewati ({exc})")
    return out


def known_ids(reviews: Iterable[Review]) -> Set[str]:
    return {r.review_id for r in reviews if r.review_id}


# ---------------------------------------------------------------------------
# Dedup
# ---------------------------------------------------------------------------


def deduplicate(reviews: Iterable[Review]) -> List[Review]:
    """Buang duplikat berdasarkan ``review_id``, pertahankan urutan pertama.

    Duplikat itu normal: Google Maps kadang me-render ulang kartu yang sama
    saat scroll, dan mode ``--resume`` bisa tumpang tindih dengan run lama.
    """
    seen: Set[str] = set()
    out: List[Review] = []
    for r in reviews:
        if not r.review_id or r.review_id in seen:
            continue
        seen.add(r.review_id)
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# Penulisan CSV / XLSX / JSONL
# ---------------------------------------------------------------------------


def _to_records(reviews: Iterable[Review], columns: List[str]) -> List[Dict]:
    rows = []
    for r in reviews:
        d = r.to_dict()
        rows.append({c: d.get(c, "") for c in columns})
    return rows


def build_anon_records(
    reviews: Iterable[Review],
    *,
    salt: str,
    hash_length: int = 8,
    scrub_text: bool = False,
) -> List[Dict]:
    """Bentuk baris anonim: nama diganti hash, opsional nama di teks disamarkan."""
    rows: List[Dict] = []
    for r in reviews:
        d = r.to_dict()
        d["reviewer_id"] = hash_name(r.reviewer_name, salt, hash_length)
        if scrub_text:
            d["review_text"] = scrub_names_in_text(
                d.get("review_text", ""), extra_names=[r.reviewer_name]
            )
        d.pop("reviewer_name", None)
        rows.append({c: d.get(c, "") for c in ANON_COLUMNS})
    return rows


def write_outputs(
    reviews: List[Review],
    *,
    raw_dir: Path,
    processed_dir: Path,
    slug: str,
    salt: str,
    hash_length: int = 8,
    anonymize: bool = True,
    scrub_text: bool = False,
    extra_formats: Optional[List[str]] = None,
) -> Dict[str, Path]:
    """Tulis CSV mentah + CSV anonim (+ format tambahan). Kembalikan path-nya."""
    import pandas as pd

    extra_formats = extra_formats or []
    raw_dir = Path(raw_dir)
    processed_dir = Path(processed_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    written: Dict[str, Path] = {}

    # -- mentah (berisi nama; folder ini masuk .gitignore) ------------------
    raw_df = pd.DataFrame(_to_records(reviews, RAW_COLUMNS), columns=RAW_COLUMNS)
    raw_csv = raw_dir / f"{slug}_reviews_raw.csv"
    raw_df.to_csv(raw_csv, index=False, encoding="utf-8-sig")
    written["raw_csv"] = raw_csv

    if "xlsx" in extra_formats:
        raw_xlsx = raw_dir / f"{slug}_reviews_raw.xlsx"
        raw_df.to_excel(raw_xlsx, index=False)
        written["raw_xlsx"] = raw_xlsx

    if "jsonl" in extra_formats:
        raw_jsonl = raw_dir / f"{slug}_reviews_raw.jsonl"
        with raw_jsonl.open("w", encoding="utf-8") as fh:
            for rec in _to_records(reviews, RAW_COLUMNS):
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        written["raw_jsonl"] = raw_jsonl

    # -- anonim (aman untuk GitHub) -----------------------------------------
    if anonymize:
        anon_rows = build_anon_records(
            reviews, salt=salt, hash_length=hash_length, scrub_text=scrub_text
        )
        anon_df = pd.DataFrame(anon_rows, columns=ANON_COLUMNS)
        anon_csv = processed_dir / f"{slug}_reviews_anon.csv"
        anon_df.to_csv(anon_csv, index=False, encoding="utf-8-sig")
        written["anon_csv"] = anon_csv

        if "xlsx" in extra_formats:
            anon_xlsx = processed_dir / f"{slug}_reviews_anon.xlsx"
            anon_df.to_excel(anon_xlsx, index=False)
            written["anon_xlsx"] = anon_xlsx

    return written


# ---------------------------------------------------------------------------
# Ringkasan
# ---------------------------------------------------------------------------


def summarize(reviews: List[Review]) -> Dict[str, object]:
    """Statistik ringkas untuk ditampilkan di akhir run."""
    total = len(reviews)
    with_text = sum(1 for r in reviews if r.has_text)
    dist: Dict[int, int] = {}
    for r in reviews:
        if r.rating is not None:
            dist[r.rating] = dist.get(r.rating, 0) + 1

    rated = [r.rating for r in reviews if r.rating is not None]
    dates = [r.date_estimated for r in reviews if r.date_estimated]

    return {
        "total": total,
        "with_text": with_text,
        "without_text": total - with_text,
        "rating_distribution": {k: dist.get(k, 0) for k in range(5, 0, -1)},
        "mean_rating": round(sum(rated) / len(rated), 3) if rated else None,
        "with_owner_reply": sum(1 for r in reviews if r.owner_reply),
        "date_min": min(dates).isoformat() if dates else None,
        "date_max": max(dates).isoformat() if dates else None,
    }


def format_summary(stats: Dict[str, object]) -> str:
    lines = [
        f"  Total ulasan          : {stats['total']}",
        f"  Ada teks ulasan       : {stats['with_text']}",
        f"  Rating saja (no teks) : {stats['without_text']}",
        f"  Rata-rata rating      : {stats['mean_rating']}",
        f"  Ada balasan pihak RS  : {stats['with_owner_reply']}",
        f"  Rentang tanggal (est) : {stats['date_min']} s/d {stats['date_max']}",
        "  Distribusi rating     :",
    ]
    dist = stats["rating_distribution"]  # type: ignore[index]
    total = max(int(stats["total"]), 1)  # type: ignore[arg-type]
    for star in range(5, 0, -1):
        n = dist.get(star, 0)  # type: ignore[union-attr]
        bar = "#" * int(round(40 * n / total))
        lines.append(f"     {star}* {n:>5}  {bar}")
    return "\n".join(lines)
