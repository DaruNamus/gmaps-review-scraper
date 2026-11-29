"""Uji parser secara offline memakai fixture HTML."""

from datetime import date, datetime

import pytest
from conftest import load_fixture

from gmaps_scraper.parser import (
    make_fallback_id,
    parse_likes,
    parse_rating,
    parse_relative_time,
    parse_review_card,
    parse_reviewer_meta,
    clean_text,
    is_edited,
)

REF = datetime(2026, 8, 12, 10, 0, 0)


# ---------------------------------------------------------------- rating ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Bintang 5", 5),
        ("Bintang 1", 1),
        ("5 bintang", 5),
        ("4.0 stars", 4),
        ("1 star", 1),
        ("Rated 3.0 out of 5,", 3),
        ("4/5", 4),
        ("3", 3),
        ("Bintang 0", None),      # di luar rentang 1-5
        ("Bintang 7", None),
        ("", None),
        (None, None),
        ("tidak ada angka", None),
    ],
)
def test_parse_rating(raw, expected):
    assert parse_rating(raw) == expected


# ------------------------------------------------------- waktu relatif ---

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("baru saja", date(2026, 8, 12)),
        ("2 jam lalu", date(2026, 8, 12)),
        ("3 hari lalu", date(2026, 8, 9)),
        ("seminggu lalu", date(2026, 8, 5)),
        ("2 minggu lalu", date(2026, 7, 29)),
        ("sebulan lalu", date(2026, 7, 12)),      # 30.44 hari
        ("2 bulan lalu", date(2026, 6, 12)),
        ("setahun lalu", date(2025, 8, 12)),
        # 2 x 365.25 hari = 730,5 hari, jadi mundur setengah hari dari
        # tanggal kalender persis. Ini konsekuensi wajar dari perkiraan
        # berbasis rata-rata; lihat test_long_span_drift_is_bounded.
        ("2 tahun lalu", date(2024, 8, 11)),
        ("a month ago", date(2026, 7, 12)),
        ("3 months ago", date(2026, 5, 13)),
        ("a year ago", date(2025, 8, 12)),
        ("Diedit 2 bulan lalu", date(2026, 6, 12)),
        ("", None),
        (None, None),
        ("entah kapan", None),
    ],
)
def test_parse_relative_time(raw, expected):
    assert parse_relative_time(raw, REF) == expected


def test_relative_time_monotonic():
    """Makin lama waktunya, makin mundur tanggalnya."""
    urutan = ["3 hari lalu", "2 minggu lalu", "3 bulan lalu", "2 tahun lalu"]
    hasil = [parse_relative_time(x, REF) for x in urutan]
    assert all(hasil[i] > hasil[i + 1] for i in range(len(hasil) - 1))


def test_long_span_drift_is_bounded():
    """Perkiraan tanggal boleh meleset, tapi harus tetap dalam batas wajar.

    Google hanya memberi waktu relatif yang dibulatkan, jadi kolom
    `date_estimated` memang perkiraan. Yang penting: selisihnya tidak
    boleh lebih dari beberapa hari untuk rentang panjang, supaya agregasi
    per kuartal/tahun tetap sahih.
    """
    for tahun in range(1, 6):
        hasil = parse_relative_time(f"{tahun} tahun lalu", REF)
        target = date(REF.year - tahun, REF.month, REF.day)
        assert abs((hasil - target).days) <= 3, f"{tahun} tahun meleset terlalu jauh"


def test_is_edited():
    assert is_edited("Diedit 2 bulan lalu")
    assert is_edited("Edited a month ago")
    assert not is_edited("2 bulan lalu")


# ------------------------------------------------------------------ suka ---

@pytest.mark.parametrize(
    "raw,expected",
    [("12", 12), ("Suka 3", 3), ("1.234", 1234), ("", 0), (None, 0), ("Helpful", 0)],
)
def test_parse_likes(raw, expected):
    assert parse_likes(raw) == expected


# -------------------------------------------------------- meta reviewer ---

def test_parse_reviewer_meta_local_guide():
    m = parse_reviewer_meta("Local Guide · 128 ulasan · 34 foto")
    assert m["is_local_guide"] is True
    assert m["review_count"] == 128


def test_parse_reviewer_meta_plain():
    m = parse_reviewer_meta("3 reviews")
    assert m["is_local_guide"] is False
    assert m["review_count"] == 3


def test_parse_reviewer_meta_empty():
    m = parse_reviewer_meta("")
    assert m == {"is_local_guide": False, "review_count": None}


# ------------------------------------------------------------ clean_text ---

def test_clean_text_preserves_content():
    """Scraper tidak boleh mengubah isi ulasan — itu tugas preprocessing."""
    src = "Bagus  sekali!!!   😊  RECOMMENDED"
    assert clean_text(src) == "Bagus sekali!!! 😊 RECOMMENDED"


def test_clean_text_nbsp():
    assert clean_text("halo dunia") == "halo dunia"


# ---------------------------------------------------------- kartu penuh ---

def test_parse_full_card():
    rv = parse_review_card(
        load_fixture("card_full_id.html"),
        place_name="RSI Sunan Kudus",
        place_slug="rsi_sunan_kudus",
        sort_mode="newest",
        language="id",
        scraped_at=REF,
        reference_time=REF,
    )
    assert rv is not None
    assert rv.review_id == "ChdDSUhNMG9nS0VJQ0FnSUMxeF9YT3ZRRRAB"
    assert rv.reviewer_name == "Siti Nurhaliza"
    assert rv.reviewer_is_local_guide is True
    assert rv.reviewer_review_count == 128
    assert rv.rating == 5
    assert rv.relative_time == "2 bulan lalu"
    assert rv.date_estimated == date(2026, 6, 12)
    assert rv.likes == 12
    assert "Pelayanan IGD cepat" in rv.review_text
    assert rv.place_name == "RSI Sunan Kudus"
    assert rv.platform == "google_maps"
    assert rv.sort_mode == "newest"


def test_owner_reply_not_mixed_into_review_text():
    """Regresi penting: balasan RS pernah ikut terbaca sebagai ulasan pasien,
    yang akan mengacaukan analisis sentimen."""
    rv = parse_review_card(load_fixture("card_full_id.html"), reference_time=REF)
    assert "menambah loket apotek" in rv.owner_reply
    assert "menambah loket apotek" not in rv.review_text
    assert rv.owner_reply_relative_time == "1 bulan lalu"


def test_parse_rating_only_card():
    rv = parse_review_card(load_fixture("card_rating_only_en.html"), reference_time=REF)
    assert rv is not None
    assert rv.rating == 2
    assert rv.review_text == ""
    assert rv.has_text is False
    assert rv.reviewer_review_count == 3
    assert rv.reviewer_is_local_guide is False
    assert rv.date_estimated == date(2025, 8, 12)


def test_parse_card_without_review_id_uses_fallback():
    rv = parse_review_card(
        load_fixture("card_no_id_edited.html"),
        place_slug="rsi_sunan_kudus",
        reference_time=REF,
    )
    assert rv is not None
    assert rv.review_id.startswith("fb_")
    assert rv.rating == 4
    assert "Dokternya komunikatif" in rv.review_text
    assert rv.date_estimated == date(2026, 8, 5)
    # URL hanya diisi kalau ID aslinya dari Google.
    assert rv.review_url == ""


def test_fallback_id_is_deterministic():
    a = make_fallback_id("Ahmad", "teks", "2 bulan lalu", "slug")
    b = make_fallback_id("Ahmad", "teks", "2 bulan lalu", "slug")
    c = make_fallback_id("Ahmad", "teks lain", "2 bulan lalu", "slug")
    assert a == b
    assert a != c


def test_parse_empty_card_returns_none():
    assert parse_review_card("<div></div>") is None
    assert parse_review_card("<div class='jftiEf'><span></span></div>") is None
