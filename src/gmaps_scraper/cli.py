"""Antarmuka baris perintah."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .config import (
    generate_salt,
    load_config,
    slugify,
    validate,
    write_salt_to_config,
)
from .models import Review
from .storage import (
    CheckpointWriter,
    deduplicate,
    format_summary,
    known_ids,
    read_checkpoint,
    summarize,
    write_outputs,
)

BANNER = r"""
+------------------------------------------------------------+
|  Google Maps Review Scraper                                |
|  Pengambil ulasan untuk keperluan riset akademik           |
+------------------------------------------------------------+
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gmaps-scraper",
        description="Ambil ulasan Google Maps sebuah tempat ke CSV (mentah + anonim).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Contoh pemakaian
----------------
  # Pakai semua pengaturan dari config.yaml
  python run.py

  # Ambil 2000 ulasan terbaru
  python run.py --target 2000 --sort newest

  # Ambil SEMUA ulasan yang tersedia, tanpa jendela browser
  python run.py --target 0 --headless

  # Tempat lain
  python run.py --url "https://maps.google.com/..." --place-name "RS Lain" --target 500

  # Lanjutkan run yang terputus
  python run.py --resume

  # Cek konfigurasi tanpa membuka browser
  python run.py --dry-run

  # Bangun ulang CSV dari checkpoint (tanpa scraping lagi)
  python run.py --export-only
""",
    )

    g_target = p.add_argument_group("target")
    g_target.add_argument("--url", help="URL Google Maps tempat yang ingin di-scrape")
    g_target.add_argument("--place-name", help="Nama tempat (untuk kolom & nama file)")
    g_target.add_argument("--slug", help="Slug nama file (default: dari place-name)")

    g_scrape = p.add_argument_group("scraping")
    g_scrape.add_argument(
        "-n", "--target", type=int, dest="target_reviews",
        help="Jumlah ulasan yang diambil. 0 = ambil semua. Default 2000.",
    )
    g_scrape.add_argument(
        "--sort", choices=["newest", "relevant", "highest", "lowest"],
        help="Urutan ulasan. Pakai 'newest' untuk dataset besar.",
    )
    g_scrape.add_argument("--lang", dest="language", choices=["id", "en"],
                          help="Bahasa antarmuka Maps")
    g_scrape.add_argument("--headless", action="store_true", default=None,
                          help="Jalankan tanpa jendela browser")
    g_scrape.add_argument("--no-headless", action="store_false", dest="headless",
                          help="Tampilkan jendela browser (berguna saat CAPTCHA)")
    g_scrape.add_argument("--no-expand", action="store_false", dest="expand_text",
                          default=None,
                          help="Jangan klik 'Lainnya' (lebih cepat, teks bisa terpotong)")
    g_scrape.add_argument(
        "--storage-state", dest="storage_state_path",
        help="Path ke storage_state.json (sesi login) dari login_session.py. "
             "Google membatasi ulasan yang terlihat tanpa login ke sekitar 10 "
             "per tempat; pakai ini untuk mengambil lebih banyak.",
    )

    g_out = p.add_argument_group("output")
    g_out.add_argument("--out-dir", help="Folder dasar output (default: data/)")
    g_out.add_argument("--formats", nargs="*", choices=["xlsx", "jsonl"],
                       help="Format tambahan selain CSV")
    g_out.add_argument("--resume", action="store_true",
                       help="Lanjutkan dari checkpoint yang ada")
    g_out.add_argument("--export-only", action="store_true",
                       help="Hanya bangun ulang CSV dari checkpoint, tanpa scraping")

    g_priv = p.add_argument_group("privasi")
    g_priv.add_argument("--salt", help="Salt untuk hash nama reviewer")
    g_priv.add_argument(
        "--generate-salt", action="store_true",
        help="Buatkan salt acak yang aman dan tulis ke config.yaml, lalu keluar",
    )
    g_priv.add_argument("--no-anonymize", action="store_false", dest="anonymize",
                        default=None, help="Jangan buat file anonim")
    g_priv.add_argument("--scrub-names", action="store_true", dest="scrub_names",
                        default=None,
                        help="Samarkan nama orang di dalam teks ulasan (heuristik)")

    p.add_argument("--config", default="config.yaml",
                   help="Path file konfigurasi (default: config.yaml)")
    p.add_argument("--dry-run", action="store_true",
                   help="Validasi konfigurasi lalu keluar, tanpa membuka browser")

    return p


def apply_overrides(cfg: Dict, args: argparse.Namespace) -> Dict:
    """Terapkan argumen CLI di atas config file."""
    if args.url:
        cfg["target"]["url"] = args.url
    if args.place_name:
        cfg["target"]["place_name"] = args.place_name
    if args.slug:
        cfg["target"]["slug"] = args.slug
    elif args.place_name and not cfg["target"].get("slug"):
        cfg["target"]["slug"] = slugify(args.place_name)
    if not cfg["target"].get("slug"):
        cfg["target"]["slug"] = slugify(cfg["target"].get("place_name", "reviews"))

    if args.target_reviews is not None:
        cfg["scrape"]["target_reviews"] = args.target_reviews
    if args.sort:
        cfg["scrape"]["sort"] = args.sort
    if args.language:
        cfg["scrape"]["language"] = args.language
    if args.headless is not None:
        cfg["scrape"]["headless"] = args.headless
    if args.expand_text is not None:
        cfg["scrape"]["expand_text"] = args.expand_text
    if args.storage_state_path:
        cfg["scrape"]["storage_state_path"] = args.storage_state_path

    if args.out_dir:
        base = Path(args.out_dir)
        cfg["output"]["raw_dir"] = str(base / "raw")
        cfg["output"]["processed_dir"] = str(base / "processed")
        cfg["output"]["checkpoint_dir"] = str(base / "checkpoints")
    if args.formats is not None:
        cfg["output"]["extra_formats"] = args.formats

    if args.salt:
        cfg["privacy"]["hash_salt"] = args.salt
    if args.anonymize is not None:
        cfg["privacy"]["anonymize"] = args.anonymize
    if args.scrub_names is not None:
        cfg["privacy"]["scrub_names_in_text"] = args.scrub_names

    return cfg


def checkpoint_path(cfg: Dict) -> Path:
    return Path(cfg["output"]["checkpoint_dir"]) / f"{cfg['target']['slug']}.jsonl"


def _finalize(cfg: Dict, reviews: List[Review]) -> None:
    """Dedup, tulis output, cetak ringkasan."""
    reviews = deduplicate(reviews)

    if not reviews:
        print("\n  Tidak ada ulasan untuk ditulis.")
        return

    print(f"\n  Menulis {len(reviews)} ulasan unik ke file...")
    written = write_outputs(
        reviews,
        raw_dir=Path(cfg["output"]["raw_dir"]),
        processed_dir=Path(cfg["output"]["processed_dir"]),
        slug=cfg["target"]["slug"],
        salt=cfg["privacy"]["hash_salt"],
        hash_length=int(cfg["privacy"]["hash_length"]),
        anonymize=bool(cfg["privacy"]["anonymize"]),
        scrub_text=bool(cfg["privacy"]["scrub_names_in_text"]),
        extra_formats=list(cfg["output"]["extra_formats"] or []),
    )

    print("\n  File yang dihasilkan:")
    for key, path in written.items():
        tag = "  (JANGAN di-commit)" if key.startswith("raw") else "  (aman di GitHub)"
        print(f"    - {path}{tag}")

    print("\n  Ringkasan dataset:")
    print(format_summary(summarize(reviews)))


def do_generate_salt(cfg_path: Path) -> int:
    """Buat salt acak dan tuliskan ke config.yaml."""
    salt = generate_salt()

    # Kalau config.yaml belum ada, salin dulu dari template.
    if not cfg_path.exists():
        example = Path("config.example.yaml")
        if example.exists():
            cfg_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"  '{cfg_path}' dibuat dari config.example.yaml")
        else:
            print(f"  '{cfg_path}' tidak ada dan template juga tidak ditemukan.")
            print(f"\n  Salt untuk kamu salin sendiri:\n\n      {salt}\n")
            return 1

    old_salt = load_config(cfg_path)["privacy"].get("hash_salt", "")
    is_replacing = old_salt and old_salt != DEFAULTS_SALT

    write_salt_to_config(cfg_path, salt)

    print("  Salt baru berhasil dibuat dan disimpan.\n")
    print(f"      {salt}\n")
    print(f"  Tersimpan di : {cfg_path.resolve()}")
    print("  Baris         : privacy -> hash_salt")
    print()
    print("  Yang perlu kamu lakukan:")
    print("    1. Simpan salt di atas di tempat aman (password manager,")
    print("       catatan pribadi). Kamu TIDAK perlu menghafalnya.")
    print("    2. Jangan bagikan ke siapa pun, jangan commit ke GitHub.")
    print("       (config.yaml sudah dikunci di .gitignore)")
    print("    3. Sudah selesai — tinggal jalankan: python run.py")
    print()

    if is_replacing:
        print("  PERINGATAN: salt lama baru saja ditimpa.")
        print("  Dataset anonim yang sudah terlanjur dibuat memakai salt lama")
        print("  punya reviewer_id yang BERBEDA dari dataset baru nanti, jadi")
        print("  keduanya tidak bisa dicocokkan. Kalau kamu masih butuh")
        print("  mencocokkannya, kembalikan salt lama secara manual.")
        print()

    return 0


# Nilai contoh di template; dipakai untuk mendeteksi salt yang belum diganti.
DEFAULTS_SALT = "ganti-dengan-salt-rahasiamu"


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    print(BANNER)

    cfg_path = Path(args.config)

    if args.generate_salt:
        return do_generate_salt(cfg_path)

    if not cfg_path.exists():
        print(f"  (config '{cfg_path}' tidak ada — memakai nilai default + argumen CLI)")
    cfg = apply_overrides(load_config(cfg_path if cfg_path.exists() else None), args)

    ckpt = checkpoint_path(cfg)

    # ---- mode export-only: cukup baca checkpoint --------------------------
    if args.export_only:
        existing = read_checkpoint(ckpt)
        if not existing:
            print(f"  Checkpoint kosong/tidak ada: {ckpt}")
            return 1
        print(f"  Membaca {len(existing)} ulasan dari checkpoint {ckpt}")
        _finalize(cfg, existing)
        return 0

    # ---- validasi ---------------------------------------------------------
    problems = validate(cfg)
    if problems:
        print("  Masalah konfigurasi:")
        for pr in problems:
            print(f"    - {pr}")
        if not args.dry_run:
            print("\n  Perbaiki dulu di config.yaml atau lewat argumen CLI.")
            return 2

    tgt = cfg["scrape"]["target_reviews"]
    print("  Rencana:")
    print(f"    Tempat   : {cfg['target']['place_name'] or '(tanpa nama)'}")
    print(f"    Slug     : {cfg['target']['slug']}")
    print(f"    Target   : {'semua' if tgt == 0 else tgt} ulasan")
    print(f"    Urutan   : {cfg['scrape']['sort']}")
    print(f"    Headless : {cfg['scrape']['headless']}")
    print(f"    Anonim   : {cfg['privacy']['anonymize']}")
    print(f"    Checkpoint: {ckpt}")
    ssp = cfg["scrape"].get("storage_state_path") or ""
    if ssp:
        tag = "ada" if Path(ssp).exists() else "TIDAK DITEMUKAN"
        print(f"    Sesi login: {ssp} ({tag})")
    else:
        print("    Sesi login: (tidak dipakai — anonim, terbatas ~10 ulasan/tempat)")

    if args.dry_run:
        print("\n  --dry-run: konfigurasi " +
              ("BERMASALAH (lihat di atas)." if problems else "terlihat baik.") +
              " Browser tidak dibuka.")
        return 1 if problems else 0

    # ---- resume -----------------------------------------------------------
    existing: List[Review] = []
    if args.resume:
        existing = read_checkpoint(ckpt)
        print(f"\n  Resume: {len(existing)} ulasan dimuat dari checkpoint.")
    elif ckpt.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = ckpt.with_suffix(f".{stamp}.jsonl.bak")
        ckpt.rename(backup)
        print(f"\n  Checkpoint lama diarsipkan ke {backup.name}")
        print("  (pakai --resume kalau ingin melanjutkannya, bukan mulai dari nol)")

    # ---- scraping ---------------------------------------------------------
    try:
        from .scraper import GoogleMapsReviewScraper, ScrapeAborted
    except ImportError:
        print("\n  ! Playwright belum terpasang. Jalankan:")
        print("      pip install -r requirements.txt")
        print("      playwright install chromium")
        return 3

    print("\n  Mulai scraping...\n")
    collected: List[Review] = list(existing)

    try:
        with CheckpointWriter(ckpt) as writer:
            scraper = GoogleMapsReviewScraper(
                cfg,
                on_review=writer.write,
                seen_ids=known_ids(existing),
            )
            new_reviews = scraper.run()
        collected.extend(new_reviews)
    except ScrapeAborted as exc:
        print(f"\n  ! Scraping dihentikan: {exc}")
        if collected:
            _finalize(cfg, collected)
        return 4
    except ImportError:
        print("\n  ! Playwright belum terpasang. Jalankan:")
        print("      pip install -r requirements.txt")
        print("      playwright install chromium")
        return 3
    except KeyboardInterrupt:
        print("\n  ! Dihentikan manual.")
        collected = read_checkpoint(ckpt)

    _finalize(cfg, collected)
    return 0


if __name__ == "__main__":
    sys.exit(main())
