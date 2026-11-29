"""Uji pembuatan salt dan penulisannya ke config.yaml."""

import conftest  # noqa: F401

from gmaps_scraper.config import (
    generate_salt,
    load_config,
    validate,
    write_salt_to_config,
)

TEMPLATE = """\
# Komentar penting yang tidak boleh hilang
target:
  url: "https://www.google.co.id/maps/place/X/@1,2,17z/"

privacy:
  # Salt untuk hashing. GANTI dengan string rahasiamu sendiri.
  hash_salt: "ganti-dengan-salt-rahasiamu"
  hash_length: 8
"""


def test_generated_salt_is_random():
    """Dua panggilan tidak boleh menghasilkan salt yang sama."""
    salts = {generate_salt() for _ in range(50)}
    assert len(salts) == 50


def test_generated_salt_is_long_enough():
    s = generate_salt()
    assert len(s) >= 30, "salt terlalu pendek untuk aman"


def test_generated_salt_is_url_safe():
    """Harus aman ditulis di YAML tanpa escaping rumit."""
    import re

    assert re.fullmatch(r"[A-Za-z0-9_\-]+", generate_salt())


def test_write_salt_preserves_comments(tmp_path):
    """Regresi: PyYAML dump akan menghapus komentar. Itu tidak boleh terjadi."""
    p = tmp_path / "config.yaml"
    p.write_text(TEMPLATE, encoding="utf-8")

    write_salt_to_config(p, "salt-baru-123")
    isi = p.read_text(encoding="utf-8")

    assert "Komentar penting yang tidak boleh hilang" in isi
    assert "GANTI dengan string rahasiamu sendiri" in isi
    assert "salt-baru-123" in isi
    assert "ganti-dengan-salt-rahasiamu" not in isi


def test_write_salt_keeps_other_settings(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(TEMPLATE, encoding="utf-8")

    write_salt_to_config(p, generate_salt())
    cfg = load_config(p)

    assert cfg["privacy"]["hash_length"] == 8
    assert cfg["target"]["url"].startswith("https://")


def test_config_valid_after_generating_salt(tmp_path):
    """Alur nyata: salt contoh ditolak, setelah --generate-salt jadi lolos."""
    p = tmp_path / "config.yaml"
    p.write_text(TEMPLATE, encoding="utf-8")

    assert any("salt" in x.lower() for x in validate(load_config(p)))

    write_salt_to_config(p, generate_salt())
    assert validate(load_config(p)) == []


def test_write_salt_when_key_missing(tmp_path):
    """Config hasil editan manual yang kehilangan baris hash_salt."""
    p = tmp_path / "config.yaml"
    p.write_text("privacy:\n  hash_length: 8\n", encoding="utf-8")

    write_salt_to_config(p, "salt-x")
    assert load_config(p)["privacy"]["hash_salt"] == "salt-x"


def test_write_salt_twice_does_not_duplicate(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(TEMPLATE, encoding="utf-8")

    write_salt_to_config(p, "salt-satu")
    write_salt_to_config(p, "salt-dua")

    isi = p.read_text(encoding="utf-8")
    assert isi.count("hash_salt") == 1
    assert load_config(p)["privacy"]["hash_salt"] == "salt-dua"
