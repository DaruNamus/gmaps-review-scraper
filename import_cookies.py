"""Jalur cadangan kalau login_session.py tetap diblokir Google ("Browser ini
mungkin tidak aman").

Google kadang menolak *login* lewat browser yang dikendalikan automation
(Playwright/Selenium/dst) apa pun yang kita lakukan untuk menyamarkannya —
ini deteksi di level protokol, bukan cuma fingerprint biasa.

Jalan keluarnya: JANGAN login lewat Playwright sama sekali. Login seperti
biasa di browser hariabmu (Chrome/Firefox/Edge asli, bukan otomatis), lalu
ekspor cookie dari sesi itu dan ubah jadi storage_state.json yang dipahami
Playwright.

Langkah:
  1. Pasang ekstensi "Cookie-Editor" di browser hariabmu
     (tersedia untuk Chrome, Firefox, Edge — cari di webstore masing-masing).
  2. Login ke accounts.google.com seperti biasa, lalu buka
     https://www.google.com/maps sampai yakin sudah login
     (foto profil/avatar akunmu muncul di pojok kanan atas).
  3. Klik ikon Cookie-Editor saat berada di tab google.com, pilih "Export" ->
     "Export as JSON", lalu simpan hasilnya sebagai sebuah file, misalnya
     cookies_google.json, di folder ini.
  4. Jalankan:
         python import_cookies.py cookies_google.json
  5. Hasilnya: auth/storage_state.json — pakai seperti biasa:
         python run.py --storage-state auth/storage_state.json

Catatan keamanan: file cookies_google.json dan auth/storage_state.json
berisi kredensial sesi aktif akunmu. Hapus cookies_google.json setelah
langkah 4 selesai (tidak dipakai lagi), dan jangan commit keduanya ke git
(auth/ sudah ada di .gitignore; tambahkan cookies_google.json juga kalau
mau simpan sementara di folder ini).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

OUT_PATH = Path("auth/storage_state.json")

# Pemetaan sameSite dari berbagai ekstensi (Cookie-Editor, EditThisCookie,
# dst.) ke nilai yang diterima Playwright: "Strict" | "Lax" | "None".
SAME_SITE_MAP = {
    "no_restriction": "None",
    "none": "None",
    "lax": "Lax",
    "strict": "Strict",
    "unspecified": "Lax",
}


def convert(raw_cookies: list) -> list:
    out = []
    for c in raw_cookies:
        name = c.get("name")
        value = c.get("value")
        domain = c.get("domain")
        if not name or value is None or not domain:
            continue

        # Expiration: beberapa ekstensi pakai 'expirationDate' (epoch detik,
        # float), yang lain 'expires'. Cookie sesi (tanpa expiry) -> -1.
        expires = c.get("expirationDate", c.get("expires", -1))
        if expires is None:
            expires = -1

        same_site_raw = str(c.get("sameSite", "unspecified")).lower()
        same_site = SAME_SITE_MAP.get(same_site_raw, "Lax")

        out.append({
            "name": name,
            "value": value,
            "domain": domain,
            "path": c.get("path", "/"),
            "expires": float(expires),
            "httpOnly": bool(c.get("httpOnly", False)),
            "secure": bool(c.get("secure", True)),
            "sameSite": same_site,
        })
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print("Pakai: python import_cookies.py <file_cookie_export.json>")
        print(__doc__)
        return 1

    src = Path(sys.argv[1])
    if not src.exists():
        print(f"File tidak ditemukan: {src}")
        return 1

    data = json.loads(src.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "cookies" in data:
        data = data["cookies"]  # beberapa ekstensi membungkus dalam {"cookies": [...]}.

    cookies = convert(data)
    google_cookies = [c for c in cookies if "google.com" in c["domain"]]

    if not google_cookies:
        print("Tidak ada cookie domain google.com ditemukan di file ini.")
        print("Pastikan kamu mengekspor saat berada di tab google.com/maps, "
              "bukan tab lain.")
        return 1

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(
        json.dumps({"cookies": google_cookies, "origins": []}, indent=2),
        encoding="utf-8",
    )

    print(f"OK — {len(google_cookies)} cookie google.com disimpan ke {OUT_PATH.resolve()}")
    print("Sekarang kamu bisa jalankan, contoh:")
    print(f"    python run.py --storage-state {OUT_PATH} --target 0 --headless")
    print("\nJangan lupa hapus file export cookie mentahnya kalau sudah tidak dipakai:")
    print(f"    rm {src}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
