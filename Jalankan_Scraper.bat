@echo off
REM ====================================================================
REM  Google Maps Review Scraper - pintasan Windows
REM  Klik dua kali file ini untuk menjalankan scraper.
REM  Instalasi dependency dilakukan otomatis pada percobaan pertama.
REM ====================================================================
setlocal
cd /d "%~dp0"

echo.
echo  ============================================================
echo   Google Maps Review Scraper
echo  ============================================================
echo.

REM --- pastikan Python ada ---------------------------------------------
python --version >nul 2>&1
if errorlevel 1 (
    echo  [X] Python tidak ditemukan.
    echo.
    echo      Install Python 3.9+ dari https://www.python.org/downloads/
    echo      PENTING: centang "Add Python to PATH" saat instalasi.
    echo.
    pause
    exit /b 1
)

REM --- buat virtual environment kalau belum ada -------------------------
if not exist ".venv\Scripts\python.exe" (
    echo  [1/4] Membuat virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo  [X] Gagal membuat virtual environment.
        pause
        exit /b 1
    )
)

set "PY=.venv\Scripts\python.exe"

REM --- pasang dependency sekali saja ------------------------------------
if not exist ".venv\.installed.ok" (
    echo  [2/4] Memasang dependency ^(butuh internet, sekali saja^)...
    "%PY%" -m pip install --upgrade pip --quiet
    "%PY%" -m pip install -r requirements.txt --quiet
    if errorlevel 1 (
        echo  [X] Gagal memasang dependency. Cek koneksi internet.
        pause
        exit /b 1
    )

    echo  [3/4] Mengunduh browser Chromium ^(sekitar 150 MB^)...
    "%PY%" -m playwright install chromium
    if errorlevel 1 (
        echo  [X] Gagal mengunduh Chromium.
        pause
        exit /b 1
    )

    echo ok> ".venv\.installed.ok"
) else (
    echo  [2/4] Dependency sudah terpasang.
    echo  [3/4] Browser sudah tersedia.
)

REM --- siapkan config.yaml + salt kalau belum ada -----------------------
if not exist "config.yaml" (
    echo.
    echo  [!] Setup pertama kali: membuat config.yaml dan salt acak...
    echo.
    "%PY%" run.py --generate-salt
    echo.
    echo  Silakan buka config.yaml kalau ingin mengubah target jumlah
    echo  ulasan atau URL tempat. Kalau tidak, tekan tombol apa saja
    echo  untuk langsung mulai scraping dengan pengaturan bawaan.
    echo.
    pause
)

REM --- jalankan ---------------------------------------------------------
echo  [4/4] Menjalankan scraper...
echo.
"%PY%" run.py %*

echo.
echo  ============================================================
echo   Selesai. Hasil ada di folder data\
echo     data\raw\        berisi nama reviewer - JANGAN di-commit
echo     data\processed\  versi anonim - aman untuk GitHub
echo  ============================================================
echo.
pause
endlocal
