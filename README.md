# Google Maps Review Scraper

Pengambil ulasan Google Maps dalam jumlah besar untuk keperluan riset
akademik maupun non-akademik. Bisa dipakai untuk **tempat mana pun** di
Google Maps — rumah sakit, restoran, hotel, destinasi wisata, dll — hanya
dengan mengganti URL target.

Dirancang untuk mengambil **ribuan ulasan**, dengan mekanisme tahan-putus
supaya proses panjang tidak perlu diulang dari nol kalau terhenti di tengah
jalan, dan dukungan sesi login untuk melewati batasan Google terhadap
pengguna anonim (lihat [Soal login](#soal-login-wajib-dibaca) di bawah).

---

## Daftar isi

- [Fitur utama](#fitur-utama)
- [Instalasi](#instalasi)
- [Soal login (wajib dibaca)](#soal-login-wajib-dibaca)
- [Cara pakai](#cara-pakai)
- [Kolom dataset](#kolom-dataset)
- [Dua berkas keluaran: mentah vs anonim](#dua-berkas-keluaran-mentah-vs-anonim)
- [Cara kerja singkat](#cara-kerja-singkat)
- [Menjalankan pengujian](#menjalankan-pengujian)
- [Troubleshooting](#troubleshooting)
- [Batasan yang perlu ditulis di paper](#batasan-yang-perlu-ditulis-di-paper)
- [Etika dan legalitas](#etika-dan-legalitas)
- [Struktur folder](#struktur-folder)
- [Sitasi](#sitasi)

---

## Fitur utama

| Fitur | Keterangan |
|---|---|
| Tempat mana pun | Cukup ganti URL Google Maps-nya; tidak terikat ke satu lokasi tertentu |
| Target fleksibel | `--target 2000`, atau `--target 0` untuk mengambil semua ulasan yang tersedia |
| Sesi login | Lewati batas ~10 ulasan/tempat yang dikenakan Google ke pengguna anonim |
| Urut terbaru | Otomatis mengatur urutan ke "Terbaru", syarat penting untuk dataset besar |
| Tahan putus | Setiap ulasan langsung ditulis ke checkpoint; `--resume` melanjutkan run yang terhenti |
| Anti duplikat | Dedup berbasis `review_id` asli dari Google |
| Teks penuh | Tombol "Lainnya" diklik otomatis supaya ulasan panjang tidak terpotong |
| Hemat memori | Kartu yang sudah diproses dikosongkan dari DOM, supaya run ribuan ulasan tidak membuat browser crash |
| Balasan pemilik tempat | Disimpan di kolom terpisah, tidak tercampur dengan ulasan pengguna |
| Privasi | Keluaran ganda: berkas mentah (lokal saja) dan berkas anonim (aman di-publish) |
| Teruji | Unit test berjalan offline, tanpa perlu membuka Google Maps |

---

## Instalasi

Butuh **Python 3.9 atau lebih baru**.

```bash
# 1. Masuk ke folder project
cd gmaps-review-scraper

# 2. (Disarankan) buat virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate

# 3. Pasang dependency
pip install -r requirements.txt

# 4. Unduh browser Chromium untuk Playwright (sekali saja, ±150 MB)
playwright install chromium
```

### Siapkan konfigurasi (satu perintah)

```bash
python run.py --generate-salt
```

Perintah ini membuat `config.yaml` dari template, membuatkan salt acak yang
aman, dan langsung menuliskannya ke file itu. Kamu tidak perlu mengarang salt
sendiri. Salt-nya juga akan ditampilkan di layar — **simpan di tempat aman**
(password manager atau catatan pribadi); tidak perlu dihafal.

`config.yaml` sudah masuk `.gitignore`, jadi salt-mu tidak akan ikut ter-push.

Setelah itu, buka `config.yaml` dan ganti `target.url`, `target.place_name`,
`target.slug` dengan tempat yang mau kamu ambil ulasannya.

### Pengguna Windows: cara paling cepat

Klik dua kali **`Jalankan_Scraper.bat`**. Skrip itu memasang dependency pada
percobaan pertama (butuh internet sekali), lalu menjalankan scraper dengan
pengaturan dari `config.yaml`.

---

## Soal login (WAJIB DIBACA)

Google membatasi jumlah ulasan yang terlihat oleh **pengguna anonim** di
sebuah tempat Maps menjadi sekitar **10 ulasan saja**, berapa pun
`target_reviews` yang kamu set. Ini berlaku untuk tempat mana pun, bukan bug
di scraper ini. Supaya bisa mengambil ratusan/ribuan ulasan, scraper perlu
"menyamar" sebagai pengguna yang sudah login — sama seperti kalau kamu
membuka Google Maps di browser biasa sambil login ke akun Google.

### Langkah 1: buat sesi login

```bash
python login_session.py
```

Jendela Chromium akan terbuka. Login manual ke akun Google-mu di jendela
itu, buka Google Maps untuk pastikan benar-benar sudah masuk (avatar akunmu
muncul di pojok kanan atas), lalu kembali ke terminal dan tekan Enter. Sesi
akan disimpan ke `auth/storage_state.json`.

Kalau Google menolak dengan pesan **"Browser ini mungkin tidak aman"**,
Google mendeteksi jendela itu sebagai browser otomatis. Pakai jalur cadangan:

```bash
python import_cookies.py <file_export_cookie.json>
```

Caranya: login seperti biasa di browser hariabmu (Chrome/Firefox/Edge asli,
bukan yang dibuka scraper), pasang ekstensi **Cookie-Editor**, buka
`google.com/maps` sampai yakin sudah login, lalu ekspor cookie sebagai JSON
lewat ekstensi itu. Detail lengkap ada di docstring `import_cookies.py`.

### Langkah 2: pakai sesi itu saat scraping

```bash
python run.py --storage-state auth/storage_state.json --target 0 --headless
```

Atau isi `scrape.storage_state_path` di `config.yaml` supaya tidak perlu
diketik ulang setiap kali.

### Catatan penting soal sesi login

- **Sesi bisa kedaluwarsa**, terutama setelah run yang sangat panjang
  (ribuan ulasan, puluhan menit scrolling terus-menerus). Google tampaknya
  mencabut sesi secara diam-diam kalau mendeteksi aktivitas yang terlihat
  seperti automation berat. Kalau scraper tiba-tiba cuma dapat segelintir
  ulasan padahal tempatnya jelas punya ribuan, jalankan ulang
  `login_session.py` untuk refresh sesi, lalu `python run.py --resume ...`
  untuk melanjutkan dari checkpoint.
- Pertimbangkan pakai **akun Google sekunder**, bukan akun utamamu, karena
  ini automation dan secara teknis rawan kena rate-limit/captcha pada akun
  yang dipakai kalau volumenya besar.
- File `auth/storage_state.json` berisi cookie sesi aktif akunmu — perlakukan
  seperti password. Sudah masuk `.gitignore`, jangan pernah di-commit atau
  dibagikan ke siapa pun.

---

## Cara pakai

```bash
# Pakai semua pengaturan dari config.yaml
python run.py

# Ambil 2000 ulasan terbaru, pakai sesi login
python run.py --target 2000 --sort newest --storage-state auth/storage_state.json

# Ambil semua ulasan yang tersedia, tanpa jendela browser
python run.py --target 0 --headless --storage-state auth/storage_state.json

# Tempat lain, tanpa mengubah config.yaml
python run.py --url "https://www.google.com/maps/place/..." \
              --place-name "Nama Tempat" --slug "nama_tempat" --target 500

# Lanjutkan run yang terputus
python run.py --resume

# Cek konfigurasi tanpa membuka browser
python run.py --dry-run

# Bangun ulang CSV dari checkpoint tanpa scraping lagi
python run.py --export-only
```

Daftar lengkap opsi: `python run.py --help`

### Opsi yang sering dipakai

| Opsi | Arti |
|---|---|
| `-n`, `--target N` | Jumlah ulasan. `0` = semua yang tersedia. |
| `--sort newest\|relevant\|highest\|lowest` | Urutan ulasan. |
| `--headless` / `--no-headless` | Sembunyikan / tampilkan jendela browser. |
| `--storage-state PATH` | Pakai sesi login dari `login_session.py`/`import_cookies.py`. |
| `--resume` | Lanjutkan dari checkpoint. |
| `--export-only` | Hanya tulis ulang CSV dari checkpoint. |
| `--salt "..."` | Salt hash, menimpa nilai di config. |
| `--generate-salt` | Buat salt acak dan simpan ke config.yaml, lalu keluar. |
| `--no-expand` | Lewati klik "Lainnya" (lebih cepat, teks bisa terpotong). |
| `--dry-run` | Validasi konfigurasi saja. |

### Berapa lama prosesnya?

Kira-kira **20–45 menit untuk 2000 ulasan**, tergantung kecepatan internet.
Jeda antar-scroll sengaja diberi variasi acak 0,6–1,4 detik plus jeda panjang
setiap 25 scroll — bukan untuk menyamar, tapi supaya beban ke server Google
tetap wajar dan halaman sempat memuat data baru.

Untuk tempat dengan ribuan ulasan, pertimbangkan jalankan dengan `--resume`
berkali-kali sambil memantau log: kalau sesi login kedaluwarsa di tengah
jalan (lihat [Soal login](#soal-login-wajib-dibaca)), checkpoint tetap aman
dan kamu tinggal refresh sesi lalu lanjutkan.

---

## Kolom dataset

| Kolom | Contoh | Keterangan |
|---|---|---|
| `review_id` | `ChdDSUhNMG9nS0VJQ...` | ID asli dari Google; dasar dedup |
| `place_name` | `Monumen Nasional` | Nama tempat |
| `platform` | `google_maps` | Berguna saat digabung dengan data dari platform lain |
| `reviewer_name` | `Siti Nurhaliza` | **Hanya di berkas mentah** |
| `reviewer_id` | `R_3f9a1c2b` | **Hanya di berkas anonim** |
| `reviewer_is_local_guide` | `True` | Penanda Local Guide |
| `reviewer_review_count` | `128` | Jumlah ulasan si reviewer |
| `rating` | `5` | Bintang 1–5 |
| `review_text` | `Pelayanan cepat...` | Apa adanya, tanpa preprocessing |
| `relative_time` | `2 bulan lalu` | Teks asli dari Google |
| `date_estimated` | `2026-06-12` | **Perkiraan** tanggal, lihat catatan di bawah |
| `likes` | `12` | Jumlah orang yang menandai bermanfaat |
| `owner_reply` | `Terima kasih atas...` | Balasan pihak pemilik tempat |
| `owner_reply_relative_time` | `1 bulan lalu` | Waktu balasan |
| `review_url` | `https://...` | Tautan langsung (mentah saja) |
| `scraped_at` | `2026-08-12T10:00:00` | Waktu pengambilan |
| `sort_mode` | `newest` | Urutan yang dipakai saat scraping |
| `language` | `id` | Bahasa antarmuka Maps saat scraping |

**Catatan penting soal `review_text`:** scraper sengaja **tidak** membersihkan
teks — emoji, huruf besar, tanda baca, dan typo dibiarkan utuh. Pembersihan
adalah tugas tahap preprocessing di pipeline analisismu sendiri, dan
memisahkan keduanya membuat penelitian bisa direproduksi ulang dari data
mentah.

---

## Dua berkas keluaran: mentah vs anonim

```
data/raw/       <slug>_reviews_raw.csv    <- ada nama reviewer, TIDAK di-commit
data/processed/ <slug>_reviews_anon.csv   <- nama diganti hash, aman di-push
```

Folder `data/raw/` sudah dikunci di `.gitignore`. Jadi kalau kamu `git add .`,
berkas mentah tidak akan ikut terkirim ke GitHub.

### Soal salt

**Salt itu apa?** Kata rahasia yang dipakai sebagai "bumbu" saat mengacak nama.
`Siti Nurhaliza` + salt-mu → `R_3f9a1c2b`. Salt yang berbeda menghasilkan kode
yang berbeda untuk nama yang sama.

**Cara membuatnya:**

```bash
python run.py --generate-salt
```

Salt dibuat pakai modul `secrets` Python (acak kriptografis, bukan
`random` yang hasilnya bisa ditebak), lalu ditulis langsung ke `config.yaml`
tanpa merusak komentar di dalamnya. Kamu tidak perlu mengarang sendiri.

**Kenapa harus pakai salt?** Nama orang berasal dari ruang kemungkinan yang
kecil. Kalau kita hanya memakai `sha256("Budi Santoso")`, siapa pun bisa
menghitung ulang hash dari daftar nama umum dan membuka identitasnya kembali
(rainbow table). Dengan HMAC + salt rahasia yang tidak ikut di-commit, hash
tidak bisa dibalik oleh pihak luar.

**Kenapa tidak boleh ganti-ganti salt?** Hash bersifat **deterministik**: nama
yang sama selalu menghasilkan ID yang sama selama salt-nya sama. Begitu salt
diganti, semua ID berubah dan dataset lama tidak bisa dicocokkan lagi dengan
yang baru.

> **Simpan salt-mu baik-baik**, misalnya di password manager. Menjalankan
> `--generate-salt` untuk kedua kalinya akan menimpa salt lama — program akan
> memberi peringatan kalau ini terjadi.

Ada juga opsi `--scrub-names` untuk menyamarkan nama orang yang tertulis
**di dalam** badan ulasan (mis. "dr. Andi"). Fitur ini **mati secara default**
karena berbasis heuristik dan rawan salah tebak — kalau dipakai untuk publikasi,
periksa manual dulu sebagian sampelnya.

---

## Cara kerja singkat

```
run.py
  └─ cli.py         baca config + argumen, atur checkpoint & resume
       └─ scraper.py    kendalikan browser: buka, login, urutkan, scroll, panen HTML
            └─ parser.py    ubah HTML kartu -> objek Review  (murni, bisa diuji)
       └─ storage.py    checkpoint JSONL -> dedup -> CSV mentah + CSV anonim
            └─ anonymize.py  HMAC-SHA256 nama reviewer
```

Pemisahan **scraper** (menyentuh browser) dan **parser** (fungsi murni) itu
disengaja: seluruh logika ekstraksi bisa diuji offline dengan fixture HTML,
tanpa perlu koneksi internet atau membuka Google Maps sama sekali.

### Strategi tahan-putus

Setiap ulasan langsung ditulis ke `data/checkpoints/<slug>.jsonl` begitu
diterima, satu baris satu ulasan, dan langsung di-flush ke disk. Kalau proses
mati di tengah jalan — internet putus, laptop mati, Ctrl+C, CAPTCHA, sesi
login kedaluwarsa — tidak ada data yang hilang. Jalankan lagi dengan
`--resume` untuk melanjutkan.

CSV baru ditulis di akhir dari isi checkpoint, sehingga CSV tidak pernah berada
dalam keadaan setengah jadi.

### Manajemen memori untuk run panjang

Google Maps tidak pernah melepas kartu ulasan lama dari DOM saat scroll
infinite — daftarnya terus tumbuh selama proses berjalan. Untuk tempat
dengan ribuan ulasan ini bisa membuat tab Chromium kehabisan memori dan
crash di tengah jalan. Begitu sebuah kartu selesai di-harvest dan di-parse,
scraper mengosongkan isinya dari DOM (sambil mempertahankan tingginya lewat
inline style supaya posisi scroll tetap valid), jadi memori tetap terkendali
sekalipun targetnya "ambil semua" di tempat dengan 5000+ ulasan.

Scraper juga memblokir permintaan gambar, font, dan media di level browser
(`context.route`) — kita cuma butuh teks di DOM, bukan tile peta, foto
tempat, atau avatar reviewer. Ini memangkas pemakaian memori & bandwidth
signifikan, dan sangat membantu kalau mesinmu pas-pasan RAM-nya.

### Ketahanan terhadap perubahan HTML Google

Google rutin mengganti nama class CSS-nya (`.jftiEf`, `.wiI7pd`, dan seterusnya
adalah nama hasil generate, bukan nama yang stabil). Karena itu setiap field
punya **daftar selector kandidat** yang dicoba berurutan, ditambah strategi
berbasis atribut semantik (`data-review-id`, `role`, `aria-label`) yang jauh
lebih awet. Kalau suatu saat scraper berhenti menemukan kartu ulasan, yang
perlu diperbarui hanyalah `SELECTORS` di `src/gmaps_scraper/parser.py`.

---

## Menjalankan pengujian

```bash
python -m pytest tests/ -q
```

Semua test berjalan **offline** memakai fixture HTML di `tests/fixtures/`.
Tidak ada test yang menghubungi Google. Yang diuji antara lain:

- parsing rating dalam berbagai lokal (`Bintang 5`, `4.0 stars`, `Rated 3.0 out of 5`, `4/5`)
- konversi waktu relatif Indonesia dan Inggris, termasuk `sebulan lalu` dan `Diedit 2 bulan lalu`
- **balasan pemilik tempat tidak boleh tercampur ke `review_text`** (regresi yang akan merusak analisis sentimen)
- ulasan bintang-saja tanpa teks (30–50% ulasan Maps memang seperti ini)
- kartu tanpa `data-review-id` (jalur ID cadangan)
- checkpoint tetap terbaca walau baris terakhir terpotong
- dedup mempertahankan entri pertama
- **tidak ada nama asli yang bocor ke berkas anonim**
- hash deterministik, tapi berubah kalau salt berbeda
- validasi config menolak salt contoh, URL non-Maps, dan target negatif

---

## Troubleshooting

**"Kartu ulasan tidak ditemukan"**
Jalankan dengan `--no-headless` supaya jendela browser terlihat, lalu perhatikan
apa yang muncul. Biasanya CAPTCHA atau dialog consent yang perlu diklik manual —
setelah kamu selesaikan, scraper akan lanjut sendiri.

**Berhenti jauh di bawah target, padahal tempatnya jelas punya banyak ulasan**
Kemungkinan besar kamu belum pakai `--storage-state` (lihat
[Soal login](#soal-login-wajib-dibaca)) — tanpa sesi login, Google membatasi
tampilan ke ~10 ulasan per tempat. Kalau sudah pakai sesi login tapi tetap
mentok rendah, sesi itu mungkin sudah kedaluwarsa — jalankan ulang
`login_session.py` lalu `--resume`.

**Prosesnya lambat**
Coba `--no-expand` (melewati klik "Lainnya"). Konsekuensinya ulasan panjang
bisa terpotong, jadi jangan dipakai kalau teks ulasan akan dianalisis.

**`playwright: command not found`**
Virtual environment belum aktif, atau `pip install -r requirements.txt` belum
dijalankan. Aktifkan venv, ulangi instalasi, lalu `playwright install chromium`.

**"Browser ini mungkin tidak aman" saat login**
Google mendeteksi `login_session.py` sebagai browser otomatis. Pakai jalur
cadangan `import_cookies.py` — lihat [Soal login](#soal-login-wajib-dibaca).

**CSV berantakan saat dibuka di Excel**
Berkas ditulis dengan encoding `utf-8-sig` yang seharusnya langsung terbaca
benar di Excel. Kalau masih bermasalah, pakai berkas `.xlsx` yang ikut dibuat.

**Ingin mengulang dari nol**
Hapus `data/checkpoints/<slug>.jsonl`, atau jalankan tanpa `--resume` —
checkpoint lama otomatis diarsipkan dengan akhiran `.bak`.

---

## Batasan yang perlu ditulis di paper

Beberapa hal ini sebaiknya disebutkan eksplisit di bagian metodologi kalau
dataset ini dipakai untuk riset:

1. **Tanggal hanya perkiraan.** Google Maps cuma menampilkan waktu relatif yang
   sudah dibulatkan. "2 bulan lalu" bisa berarti 46 sampai 75 hari lalu. Kolom
   `date_estimated` dihitung dari rata-rata panjang satuan waktu (bulan =
   30,44 hari), jadi layak untuk analisis tren per kuartal atau per tahun,
   tapi tidak untuk klaim tanggal presisi. Teks aslinya tetap disimpan di
   `relative_time` supaya bisa diaudit.

2. **Bukan sensus, tapi sampel.** Google tidak menampilkan seluruh ulasan lewat
   antarmuka web — bahkan dengan sesi login sekalipun biasanya ada selisih
   beberapa persen dari jumlah yang diklaim di halaman ringkasan tempat — dan
   urutan pemuatan bisa berbeda antar-sesi. Sebut jumlah yang benar-benar
   berhasil diambil, bukan jumlah total yang diklaim Google.

3. **Bias platform.** Orang yang menulis ulasan Google Maps bukan sampel acak
   dari seluruh pengunjung/pasien/pelanggan. Pengalaman yang sangat baik dan
   sangat buruk cenderung lebih terwakili daripada pengalaman biasa-biasa saja.

4. **Ulasan tanpa teks.** 30–50% ulasan hanya berisi bintang. Untuk analisis
   sentimen berbasis teks, ulasan ini harus disaring — laporkan berapa banyak
   yang tersisa setelah penyaringan.

5. **Waktu pengambilan.** Ulasan bisa diedit atau dihapus kapan saja. Kolom
   `scraped_at` mencatat kapan datanya diambil; cantumkan tanggal itu di paper
   supaya penelitian bisa direproduksi.

---

## Etika dan legalitas

- Data yang diambil adalah ulasan yang **sudah dipublikasikan** oleh penulisnya
  di halaman publik Google Maps.
- Alat ini memberi jeda antar-permintaan supaya beban ke server Google wajar.
  Jangan menghilangkan jeda tersebut.
- Nama reviewer adalah **data pribadi**. Jangan publikasikan berkas mentah;
  pakai berkas anonim untuk lampiran paper maupun untuk repositori publik.
- Automated scraping, termasuk fitur sesi login di tool ini, bisa bertentangan
  dengan Terms of Service Google. Pakai seperlunya, pertimbangkan akun Google
  sekunder (bukan akun utamamu), sebutkan metode pengambilan data secara
  transparan kalau dipakai untuk riset, dan jangan mendistribusikan ulang
  data mentah.
- Kalau penelitianmu butuh persetujuan komite etik, urus itu sebelum
  mengumpulkan data — bukan sesudahnya.

---

## Struktur folder

```
gmaps-review-scraper/
├── run.py                       titik masuk utama
├── login_session.py             buat sesi login (login manual sekali)
├── import_cookies.py            jalur cadangan: impor cookie dari browser biasa
├── config.example.yaml          template konfigurasi (salin jadi config.yaml)
├── requirements.txt
├── Jalankan_Scraper.bat         pintasan untuk Windows
├── README.md
├── LICENSE
├── CITATION.cff                  metadata sitasi (tombol "Cite this repository")
├── .gitignore                   mengunci data/raw/, auth/, config.yaml agar tidak ter-commit
├── src/gmaps_scraper/
│   ├── cli.py                   argumen, resume, ringkasan akhir
│   ├── config.py                default -> config.yaml -> argumen CLI
│   ├── scraper.py                kendali browser Playwright (termasuk sesi login & pruning DOM)
│   ├── parser.py                HTML -> Review (fungsi murni, teruji)
│   ├── storage.py               checkpoint, dedup, CSV/XLSX
│   ├── anonymize.py             HMAC-SHA256 nama reviewer
│   └── models.py                skema kolom dataset
├── tests/
│   ├── fixtures/                contoh HTML kartu ulasan
│   └── test_*.py
└── data/
    ├── raw/                     berkas berisi nama  (di-gitignore)
    ├── processed/               berkas anonim       (aman di-commit)
    └── checkpoints/             JSONL tahan-putus   (di-gitignore)
```

---

## Sitasi

Repo ini punya [`CITATION.cff`](CITATION.cff), jadi tombol **"Cite this
repository"** tersedia di sidebar kanan halaman GitHub.

---

## Lisensi

MIT — lihat [LICENSE](LICENSE). Lisensi ini berlaku untuk **kode**, bukan untuk
data ulasan yang kamu kumpulkan dengannya.
