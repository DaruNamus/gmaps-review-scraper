"""Buat sesi login Google sekali, dipakai ulang oleh scraper.

JALANKAN INI SENDIRI DI TERMINALMU (bukan lewat agen otomatis) — skrip ini
membuka jendela browser asli supaya kamu bisa mengetik email & password Google
sendiri. Tidak ada kredensial yang disentuh atau dikirim oleh kode ini; ia
cuma menunggu kamu selesai login, lalu menyimpan cookie sesi ke sebuah file.

Kenapa perlu ini?
Google membatasi jumlah ulasan yang terlihat oleh pengguna ANONIM di sebuah
tempat Maps menjadi sekitar 10 ulasan saja. Supaya scraper bisa mengambil
ratusan/ribuan ulasan seperti dirancang, ia perlu "menyamar" sebagai pengguna
yang sudah login — sama seperti kalau kamu membuka Google Maps di browser
biasa sambil login.

Pakai:
    python login_session.py
    # jendela Chromium terbuka -> login manual ke akun Google -> buka
    # halaman Google Maps mana saja untuk pastikan sudah benar-benar login ->
    # kembali ke terminal, tekan Enter.

Hasil: auth/storage_state.json

Lalu pakai filenya:
    python run.py --storage-state auth/storage_state.json
    # atau isi scrape.storage_state_path di config.yaml

Catatan keamanan:
  - File auth/storage_state.json berisi cookie sesi aktif akunmu. Perlakukan
    seperti password: jangan commit ke git (sudah ada di .gitignore), jangan
    kirim ke siapa pun.
  - Pertimbangkan pakai akun Google sekunder/khusus riset, bukan akun utama,
    karena ini automation dan secara teknis melanggar ToS Google Maps kalau
    dipakai berlebihan. Beri jeda wajar antar-scraping (sudah diatur di
    config.yaml -> timing).
  - Sesi bisa kedaluwarsa. Kalau scraper tiba-tiba berhenti dapat ulasan baru
    padahal biasanya lancar, jalankan ulang skrip ini untuk refresh sesi.
"""

from __future__ import annotations

import sys
from pathlib import Path

OUT_PATH = Path("auth/storage_state.json")


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright belum terpasang. Jalankan dulu:")
        print("    pip install -r requirements.txt")
        print("    playwright install chromium")
        return 1

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print(__doc__)
    print("Membuka jendela Chromium...\n")

    # User agent desktop Chrome yang wajar -- kalau browser "terlihat" seperti
    # Playwright/Selenium bawaan (UA aneh, navigator.webdriver=true, dst),
    # Google langsung menolak dengan "Browser ini mungkin tidak aman".
    user_agent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ],
        )
        context = browser.new_context(
            locale="id-ID",
            timezone_id="Asia/Jakarta",
            viewport={"width": 1440, "height": 900},
            user_agent=user_agent,
        )
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        page = context.new_page()
        page.goto("https://accounts.google.com/ServiceLogin?continue=https://www.google.com/maps")

        print("1. Login ke akun Google-mu di jendela yang baru terbuka.")
        print("2. Setelah masuk, pastikan kamu benar-benar di Google Maps")
        print("   (bukan halaman 'pilih akun' atau verifikasi 2 langkah yang")
        print("   masih menggantung).")
        print("3. Kembali ke terminal ini, lalu tekan Enter.\n")
        input("Tekan Enter setelah selesai login... ")

        context.storage_state(path=str(OUT_PATH))
        print(f"\nSesi disimpan ke: {OUT_PATH.resolve()}")
        print("Sekarang kamu bisa jalankan, contoh:")
        print(f"    python run.py --storage-state {OUT_PATH} --target 0 --headless")

        browser.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
