"""Uji anonimisasi: harus deterministik, tapi tidak bisa dibalik tanpa salt."""

import conftest  # noqa: F401  (menyiapkan sys.path)

from gmaps_scraper.anonymize import (
    collision_report,
    hash_name,
    normalize_name,
    scrub_names_in_text,
)

SALT = "salt-uji-coba"


def test_hash_is_deterministic():
    assert hash_name("Siti Nurhaliza", SALT) == hash_name("Siti Nurhaliza", SALT)


def test_hash_normalizes_case_and_spacing():
    """Satu orang harus dapat satu ID, walau penulisannya sedikit berbeda."""
    a = hash_name("Siti Nurhaliza", SALT)
    b = hash_name("  siti   NURHALIZA ", SALT)
    assert a == b


def test_different_names_differ():
    assert hash_name("Ahmad", SALT) != hash_name("Budi", SALT)


def test_salt_changes_output():
    """Tanpa salt yang benar, hash tidak bisa dicocokkan — inti perlindungannya."""
    assert hash_name("Ahmad", "salt-a") != hash_name("Ahmad", "salt-b")


def test_hash_format():
    h = hash_name("Ahmad", SALT, length=8)
    assert h.startswith("R_")
    assert len(h) == len("R_") + 8


def test_empty_name():
    assert hash_name("", SALT) == "R_anonymous"
    assert hash_name("   ", SALT) == "R_anonymous"


def test_name_not_recoverable_from_hash():
    """Hash tidak boleh mengandung potongan nama aslinya."""
    h = hash_name("Siti Nurhaliza", SALT)
    assert "siti" not in h.lower()
    assert "nurhaliza" not in h.lower()


def test_normalize_name():
    assert normalize_name("  Budi   Santoso ") == "budi santoso"
    assert normalize_name("") == ""


def test_no_collisions_on_realistic_names():
    names = [f"Pasien {i}" for i in range(3000)] + [
        "Siti Nurhaliza", "Ahmad Fauzi", "Budi Santoso", "John Doe",
    ]
    assert collision_report(names, SALT, length=8) == []


def test_scrub_names_in_text():
    txt = "Terima kasih dr. Andi Wijaya dan suster Rina, pelayanannya bagus."
    out = scrub_names_in_text(txt)
    assert "Andi Wijaya" not in out
    assert "Rina" not in out
    assert "[NAMA]" in out
    assert "pelayanannya bagus" in out


def test_scrub_extra_names():
    out = scrub_names_in_text("Saya Bambang, puas sekali", extra_names=["Bambang"])
    assert "Bambang" not in out
    assert "puas sekali" in out


def test_scrub_leaves_normal_text_alone():
    txt = "Antrean apotek lama sekali, mohon ditambah loketnya."
    assert scrub_names_in_text(txt) == txt
