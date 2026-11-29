"""Uji checkpoint, dedup, dan penulisan output."""

from datetime import date, datetime

import conftest  # noqa: F401

from gmaps_scraper.models import ANON_COLUMNS, RAW_COLUMNS, Review
from gmaps_scraper.storage import (
    CheckpointWriter,
    build_anon_records,
    deduplicate,
    known_ids,
    read_checkpoint,
    summarize,
    write_outputs,
)

SALT = "salt-uji-coba"


def make_review(i: int, rating: int = 5, text: str = "bagus") -> Review:
    return Review(
        review_id=f"id_{i}",
        rating=rating,
        review_text=text,
        reviewer_name=f"Pasien {i}",
        relative_time="2 bulan lalu",
        date_estimated=date(2026, 6, 12),
        likes=i,
        place_name="RSI Sunan Kudus",
        scraped_at=datetime(2026, 8, 12, 10, 0, 0),
        sort_mode="newest",
        language="id",
    )


# ------------------------------------------------------------ checkpoint ---

def test_checkpoint_roundtrip(tmp_path):
    path = tmp_path / "ckpt.jsonl"
    originals = [make_review(i) for i in range(5)]

    with CheckpointWriter(path) as w:
        for r in originals:
            w.write(r)

    loaded = read_checkpoint(path)
    assert len(loaded) == 5
    assert loaded[0].review_id == "id_0"
    assert loaded[0].reviewer_name == "Pasien 0"
    assert loaded[0].date_estimated == date(2026, 6, 12)
    assert loaded[0].scraped_at == datetime(2026, 8, 12, 10, 0, 0)


def test_checkpoint_survives_truncated_last_line(tmp_path):
    """Simulasi proses mati saat menulis: baris terakhir terpotong.
    Data sebelumnya harus tetap terbaca."""
    path = tmp_path / "ckpt.jsonl"
    with CheckpointWriter(path) as w:
        for r in [make_review(i) for i in range(3)]:
            w.write(r)
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{"review_id": "id_rusak", "rating": 5')  # sengaja tidak ditutup

    loaded = read_checkpoint(path)
    assert len(loaded) == 3


def test_read_missing_checkpoint(tmp_path):
    assert read_checkpoint(tmp_path / "tidak_ada.jsonl") == []


def test_checkpoint_append_mode(tmp_path):
    """Run kedua menambah, bukan menimpa."""
    path = tmp_path / "ckpt.jsonl"
    with CheckpointWriter(path) as w:
        w.write(make_review(0))
    with CheckpointWriter(path) as w:
        w.write(make_review(1))
    assert len(read_checkpoint(path)) == 2


# ----------------------------------------------------------------- dedup ---

def test_deduplicate_keeps_first():
    a, b = make_review(1, text="pertama"), make_review(1, text="kedua")
    out = deduplicate([a, b, make_review(2)])
    assert len(out) == 2
    assert out[0].review_text == "pertama"


def test_known_ids():
    assert known_ids([make_review(1), make_review(2)]) == {"id_1", "id_2"}


# ------------------------------------------------------------- anonimisasi ---

def test_anon_records_drop_name():
    rows = build_anon_records([make_review(1)], salt=SALT)
    assert "reviewer_name" not in rows[0]
    assert rows[0]["reviewer_id"].startswith("R_")
    assert list(rows[0].keys()) == ANON_COLUMNS


def test_anon_id_stable_across_calls():
    r = make_review(1)
    a = build_anon_records([r], salt=SALT)[0]["reviewer_id"]
    b = build_anon_records([r], salt=SALT)[0]["reviewer_id"]
    assert a == b


# ---------------------------------------------------------------- output ---

def test_write_outputs(tmp_path):
    import pandas as pd

    reviews = [make_review(i, rating=(i % 5) + 1) for i in range(10)]
    written = write_outputs(
        reviews,
        raw_dir=tmp_path / "raw",
        processed_dir=tmp_path / "processed",
        slug="uji",
        salt=SALT,
        extra_formats=[],
    )

    assert written["raw_csv"].exists()
    assert written["anon_csv"].exists()

    raw = pd.read_csv(written["raw_csv"])
    anon = pd.read_csv(written["anon_csv"])

    assert list(raw.columns) == RAW_COLUMNS
    assert list(anon.columns) == ANON_COLUMNS
    assert len(raw) == len(anon) == 10

    # Yang paling penting: tidak ada nama asli yang bocor ke file anonim.
    assert "reviewer_name" not in anon.columns
    joined = anon.to_csv(index=False)
    for r in reviews:
        assert r.reviewer_name not in joined


def test_summarize():
    reviews = [make_review(i, rating=5) for i in range(3)]
    reviews += [make_review(10 + i, rating=1, text="") for i in range(2)]
    s = summarize(reviews)

    assert s["total"] == 5
    assert s["with_text"] == 3
    assert s["without_text"] == 2
    assert s["rating_distribution"][5] == 3
    assert s["rating_distribution"][1] == 2
    assert s["mean_rating"] == 3.4
