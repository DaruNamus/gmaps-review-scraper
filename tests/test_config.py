"""Uji pemuatan konfigurasi dan validasi."""

import conftest  # noqa: F401
import yaml

from gmaps_scraper.config import load_config, slugify, validate

VALID_URL = "https://www.google.co.id/maps/place/RSI+SUNAN+KUDUS/@-6.79,110.81,17z/"


def base_cfg():
    cfg = load_config(None)
    cfg["target"]["url"] = VALID_URL
    cfg["privacy"]["hash_salt"] = "salt-asli-saya"
    return cfg


def test_defaults_loaded():
    cfg = load_config(None)
    assert cfg["scrape"]["target_reviews"] == 2000
    assert cfg["scrape"]["sort"] == "newest"


def test_yaml_overrides_defaults(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(
        yaml.safe_dump({"scrape": {"target_reviews": 500}}), encoding="utf-8"
    )
    cfg = load_config(p)
    assert cfg["scrape"]["target_reviews"] == 500
    # Kunci lain tetap memakai default (deep merge, bukan replace).
    assert cfg["scrape"]["sort"] == "newest"
    assert cfg["privacy"]["hash_length"] == 8


def test_missing_config_falls_back(tmp_path):
    cfg = load_config(tmp_path / "tidak_ada.yaml")
    assert cfg["scrape"]["target_reviews"] == 2000


def test_validate_ok():
    assert validate(base_cfg()) == []


def test_validate_rejects_empty_url():
    cfg = base_cfg()
    cfg["target"]["url"] = ""
    assert any("url" in p.lower() for p in validate(cfg))


def test_validate_rejects_non_maps_url():
    cfg = base_cfg()
    cfg["target"]["url"] = "https://example.com/page"
    assert any("google maps" in p.lower() for p in validate(cfg))


def test_validate_rejects_bad_sort():
    cfg = base_cfg()
    cfg["scrape"]["sort"] = "terbaru"
    assert any("sort" in p.lower() for p in validate(cfg))


def test_validate_warns_on_default_salt():
    """Salt contoh tidak boleh lolos — kalau lolos, hash bisa dibalik siapa pun."""
    cfg = base_cfg()
    cfg["privacy"]["hash_salt"] = "ganti-dengan-salt-rahasiamu"
    assert any("salt" in p.lower() for p in validate(cfg))


def test_validate_rejects_negative_target():
    cfg = base_cfg()
    cfg["scrape"]["target_reviews"] = -5
    assert any("target_reviews" in p for p in validate(cfg))


def test_target_zero_is_allowed():
    """0 berarti 'ambil semua', bukan error."""
    cfg = base_cfg()
    cfg["scrape"]["target_reviews"] = 0
    assert validate(cfg) == []


def test_slugify():
    assert slugify("RSI Sunan Kudus") == "rsi_sunan_kudus"
    assert slugify("RS. Umum — Daerah!") == "rs_umum_daerah"
    assert slugify("") == "reviews"


def test_example_config_is_valid_yaml():
    """config.example.yaml harus selalu bisa dimuat."""
    from pathlib import Path

    example = Path(__file__).resolve().parents[1] / "config.example.yaml"
    cfg = load_config(example)
    assert cfg["target"]["url"].startswith("https://")
    assert cfg["scrape"]["target_reviews"] == 2000
