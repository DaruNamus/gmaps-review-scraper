"""Pengendali browser: buka Google Maps, urutkan, scroll, panen ulasan.

Semua interaksi dengan browser terkumpul di sini. Logika ekstraksi teks ada
di :mod:`parser` (murni, bisa diuji offline).

Alur kerja:
    1. Buka URL tempat.
    2. Setujui dialog cookie/consent kalau muncul.
    3. Pastikan panel ulasan terbuka (klik tab "Ulasan" kalau perlu).
    4. Set urutan menjadi "Terbaru" (penting untuk dataset besar).
    5. Scroll kontainer daftar ulasan berulang kali; setiap putaran:
         - klik semua tombol "Lainnya" agar teks penuh termuat,
         - ambil HTML kartu yang **belum** pernah dilihat,
         - parse dan simpan ke checkpoint.
    6. Berhenti saat target tercapai atau daftar mentok.
"""

from __future__ import annotations

import random
import time
from datetime import datetime
from typing import Callable, Dict, List, Optional, Set

from .models import Review
from .parser import SELECTORS, SORT_INDEX, parse_review_card

# Teks tombol persetujuan cookie di berbagai lokal.
CONSENT_TEXTS = [
    "Terima semua",
    "Setuju untuk semua",
    "Accept all",
    "Saya setuju",
    "I agree",
    "Alle akzeptieren",
]

# User agent desktop yang wajar. Bukan untuk menyamar, tapi supaya Google
# menyajikan tata letak desktop yang selectornya kita dukung.
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class ScrapeAborted(Exception):
    """Dilempar saat scraping tidak bisa dilanjutkan (mis. panel tak ketemu)."""


class GoogleMapsReviewScraper:
    def __init__(
        self,
        cfg: Dict,
        *,
        on_review: Optional[Callable[[Review], None]] = None,
        seen_ids: Optional[Set[str]] = None,
        log: Callable[[str], None] = print,
    ):
        self.cfg = cfg
        self.on_review = on_review or (lambda r: None)
        self.seen_ids: Set[str] = set(seen_ids or set())
        self.log = log
        self.reviews: List[Review] = []
        self._scroll_count = 0

    # -- utilitas -----------------------------------------------------------

    def _sleep(self) -> None:
        t = self.cfg["timing"]
        time.sleep(random.uniform(t["scroll_delay_min"], t["scroll_delay_max"]))

    def _maybe_long_pause(self) -> None:
        t = self.cfg["timing"]
        every = int(t.get("long_pause_every") or 0)
        if every and self._scroll_count and self._scroll_count % every == 0:
            self.log(f"    (jeda {t['long_pause_seconds']}s biar tidak agresif)")
            time.sleep(float(t["long_pause_seconds"]))

    @staticmethod
    def _try_selectors(page, keys: List[str], timeout_ms: int = 4000):
        """Kembalikan locator pertama yang benar-benar ada di halaman."""
        for sel in keys:
            loc = page.locator(sel).first
            try:
                loc.wait_for(state="attached", timeout=timeout_ms)
                return loc
            except Exception:
                continue
        return None

    # -- langkah-langkah ----------------------------------------------------

    def _handle_consent(self, page) -> None:
        """Klik tombol persetujuan cookie kalau Google menampilkannya."""
        try:
            if "consent." not in page.url.lower():
                # Kadang consent muncul sebagai dialog, bukan halaman terpisah.
                dialog = page.locator("form[action*='consent'] button").first
                if dialog.count() == 0:
                    return
        except Exception:
            return

        for text in CONSENT_TEXTS:
            try:
                btn = page.get_by_role("button", name=text, exact=False).first
                if btn.count() > 0:
                    btn.click(timeout=5000)
                    self.log(f"  > Consent disetujui ('{text}')")
                    page.wait_for_load_state("domcontentloaded", timeout=20000)
                    return
            except Exception:
                continue

    def _open_reviews_panel(self, page) -> None:
        """Pastikan daftar ulasan terlihat.

        URL yang mengandung ``!9m1!1b1`` sudah langsung membuka tab ulasan.
        Kalau tidak, kita klik tab "Ulasan" secara manual.
        """
        card = self._try_selectors(page, SELECTORS["review_card"], timeout_ms=6000)
        if card is not None:
            return

        self.log("  > Panel ulasan belum terbuka, mencoba klik tab 'Ulasan'...")
        tab = self._try_selectors(page, SELECTORS["reviews_tab"], timeout_ms=8000)
        if tab is not None:
            try:
                tab.click(timeout=8000)
                self._sleep()
            except Exception as exc:
                self.log(f"    ! gagal klik tab: {exc}")

        card = self._try_selectors(page, SELECTORS["review_card"], timeout_ms=15000)
        if card is None:
            raise ScrapeAborted(
                "Kartu ulasan tidak ditemukan. Kemungkinan penyebab:\n"
                "  - URL bukan halaman tempat (place) yang benar\n"
                "  - Google menampilkan CAPTCHA -> jalankan dengan --no-headless\n"
                "  - Struktur HTML Maps berubah -> perbarui SELECTORS di parser.py"
            )

    def _set_sort(self, page, sort_mode: str) -> None:
        """Ubah urutan ulasan.

        'newest' sangat disarankan: mode 'relevant' (default Google) sering
        berhenti memuat setelah beberapa ratus ulasan, sehingga target 2000
        tidak akan pernah tercapai.
        """
        if sort_mode == "relevant":
            self.log("  > Urutan dibiarkan default (Paling relevan)")
            return

        idx = SORT_INDEX.get(sort_mode)
        if idx is None:
            self.log(f"  ! sort '{sort_mode}' tidak dikenal, memakai default")
            return

        btn = self._try_selectors(page, SELECTORS["sort_button"], timeout_ms=8000)
        if btn is None:
            self.log("  ! Tombol urutkan tidak ditemukan — lanjut dengan urutan default")
            return

        try:
            btn.click(timeout=8000)
            self._sleep()
            items = None
            for sel in SELECTORS["sort_menu_item"]:
                cand = page.locator(sel)
                if cand.count() > idx:
                    items = cand
                    break
            if items is None:
                self.log("  ! Menu urutan tidak muncul — lanjut dengan urutan default")
                return
            items.nth(idx).click(timeout=8000)
            self.log(f"  > Urutan diset ke '{sort_mode}'")
            time.sleep(2.0)  # tunggu daftar dimuat ulang dari awal
        except Exception as exc:
            self.log(f"  ! Gagal mengatur urutan ({exc}) — lanjut dengan default")

    def _find_scroll_container(self, page) -> str:
        """Cari selector kontainer daftar ulasan yang bisa di-scroll."""
        for sel in SELECTORS["scroll_container"]:
            try:
                ok = page.evaluate(
                    """(sel) => {
                        const els = document.querySelectorAll(sel);
                        for (const el of els) {
                            if (el.scrollHeight > el.clientHeight + 50) return true;
                        }
                        return false;
                    }""",
                    sel,
                )
                if ok:
                    return sel
            except Exception:
                continue

        # Cadangan: cari elemen scrollable mana pun yang memuat kartu ulasan.
        self.log("  ! Kontainer scroll spesifik tidak ketemu, memakai deteksi umum")
        return "__auto__"

    def _scroll(self, page, container_sel: str) -> None:
        """Geser daftar ulasan ke bawah."""
        page.evaluate(
            """(sel) => {
                let el = null;
                if (sel === '__auto__') {
                    const cards = document.querySelector('div[data-review-id]');
                    el = cards ? cards.closest('div[tabindex="-1"]') : null;
                    if (!el) {
                        const all = Array.from(document.querySelectorAll('div'));
                        el = all.find(d => d.scrollHeight > d.clientHeight + 200
                                            && d.querySelector('div[data-review-id]'));
                    }
                } else {
                    const els = document.querySelectorAll(sel);
                    for (const c of els) {
                        if (c.scrollHeight > c.clientHeight + 50) { el = c; break; }
                    }
                }
                if (el) {
                    el.scrollTop = el.scrollHeight;
                } else {
                    window.scrollTo(0, document.body.scrollHeight);
                }
            }""",
            container_sel,
        )
        self._scroll_count += 1

    def _expand_all(self, page) -> int:
        """Klik semua tombol "Lainnya" agar teks ulasan tidak terpotong.

        Dilakukan lewat JavaScript, bukan klik satu per satu lewat Playwright:
        untuk 2000 ulasan, klik nyata satu per satu bisa memakan puluhan menit.
        """
        try:
            return page.evaluate(
                """(sels) => {
                    let n = 0;
                    for (const sel of sels) {
                        for (const b of document.querySelectorAll(sel)) {
                            if (b.offsetParent !== null) { b.click(); n++; }
                        }
                    }
                    return n;
                }""",
                SELECTORS["expand_button"],
            )
        except Exception:
            return 0

    def _prune(self, page, ids: List[str]) -> None:
        """Kosongkan kartu ulasan yang sudah selesai diproses.

        Google Maps tidak pernah melepas kartu lama dari DOM saat scroll
        infinite — daftarnya cuma terus tumbuh. Untuk tempat dengan ribuan
        ulasan ini membuat tab Chrome kehabisan memori dan crash (pernah
        kejadian: berhenti di ~4970 dari 5278 ulasan). Begitu sebuah kartu
        sudah di-harvest dan di-parse, isinya tidak dibutuhkan lagi di
        halaman, jadi kita kosongkan (bukan hapus elemennya) sambil
        menjaga tinggi aslinya lewat inline style supaya scrollHeight
        kontainer tidak berubah dan posisi scroll tetap valid.
        """
        if not ids:
            return
        try:
            page.evaluate(
                """([sels, ids]) => {
                    const idSet = new Set(ids);
                    for (const sel of sels) {
                        const els = document.querySelectorAll(sel);
                        if (!els.length) continue;
                        for (const el of els) {
                            const id = el.getAttribute('data-review-id');
                            if (id && idSet.has(id) && !el.hasAttribute('data-pruned')) {
                                const h = el.offsetHeight;
                                el.setAttribute('data-pruned', '1');
                                el.innerHTML = '';
                                el.style.height = h + 'px';
                                el.style.minHeight = h + 'px';
                            }
                        }
                        break;  // selektor pertama yang cocok saja, sama seperti _harvest
                    }
                }""",
                [SELECTORS["review_card"], ids],
            )
        except Exception:
            pass  # pruning gagal bukan alasan untuk menghentikan scraping

    def _harvest(self, page) -> List[str]:
        """Ambil outerHTML kartu ulasan yang belum pernah diproses."""
        return page.evaluate(
            """([sels, known]) => {
                const knownSet = new Set(known);
                const out = [];
                const seenThisPass = new Set();
                for (const sel of sels) {
                    for (const el of document.querySelectorAll(sel)) {
                        const id = el.getAttribute('data-review-id') || '';
                        if (id) {
                            if (knownSet.has(id) || seenThisPass.has(id)) continue;
                            seenThisPass.add(id);
                        }
                        out.push(el.outerHTML);
                    }
                    if (out.length) break;   // selector pertama yang cocok saja
                }
                return out;
            }""",
            [SELECTORS["review_card"], list(self.seen_ids)],
        )

    # -- alur utama ---------------------------------------------------------

    def run(self) -> List[Review]:
        from playwright.sync_api import sync_playwright

        c = self.cfg
        target = int(c["scrape"]["target_reviews"])
        unlimited = target == 0
        place_name = c["target"]["place_name"]
        slug = c["target"]["slug"]
        sort_mode = c["scrape"]["sort"]
        lang = c["scrape"]["language"]
        timeout_ms = int(c["timing"]["page_timeout"]) * 1000

        goal_txt = "semua yang tersedia" if unlimited else f"{target} ulasan"
        self.log(f"  Target: {goal_txt} | urutan: {sort_mode} | bahasa: {lang}")
        if self.seen_ids:
            self.log(f"  Melanjutkan run sebelumnya ({len(self.seen_ids)} sudah ada)")

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=bool(c["scrape"]["headless"]),
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                ],
            )
            storage_state_path = c["scrape"].get("storage_state_path") or None
            if storage_state_path and not __import__("os").path.exists(storage_state_path):
                self.log(f"  ! storage_state '{storage_state_path}' tidak ditemukan — "
                          f"lanjut tanpa sesi login (hasil akan terbatas).")
                storage_state_path = None
            elif storage_state_path:
                self.log(f"  > Memakai sesi login: {storage_state_path}")

            context = browser.new_context(
                locale="id-ID" if lang == "id" else "en-US",
                timezone_id="Asia/Jakarta",
                viewport={"width": 1440, "height": 900},
                user_agent=DEFAULT_UA,
                storage_state=storage_state_path,
            )
            # Sembunyikan penanda otomasi paling dasar.
            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            # Kita cuma butuh teks di DOM, bukan tampilan visualnya — blokir
            # gambar (termasuk tile peta & avatar reviewer), font, dan media
            # supaya pemakaian memori & bandwidth jauh lebih kecil. Penting
            # untuk run panjang (ribuan ulasan) di mesin dengan RAM terbatas.
            context.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type in ("image", "media", "font")
                else route.continue_(),
            )
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            try:
                url = c["target"]["url"]
                sep = "&" if "?" in url else "?"
                self.log("  > Membuka halaman...")
                page.goto(f"{url}{sep}hl={lang}", wait_until="domcontentloaded")
                self._handle_consent(page)
                self._open_reviews_panel(page)
                self._set_sort(page, sort_mode)

                container = self._find_scroll_container(page)
                self.log(f"  > Kontainer scroll: {container}")

                stale = 0
                max_stale = int(c["timing"]["max_stale_scrolls"])
                expand = bool(c["scrape"]["expand_text"])

                while True:
                    if expand:
                        self._expand_all(page)
                        time.sleep(0.35)

                    new_count = 0
                    harvested_ids: List[str] = []
                    for html in self._harvest(page):
                        rv = parse_review_card(
                            html,
                            place_name=place_name,
                            place_slug=slug,
                            sort_mode=sort_mode,
                            language=lang,
                            scraped_at=datetime.now(),
                        )
                        if rv is None or rv.review_id in self.seen_ids:
                            continue
                        self.seen_ids.add(rv.review_id)
                        self.reviews.append(rv)
                        self.on_review(rv)
                        new_count += 1
                        harvested_ids.append(rv.review_id)

                    # Lepaskan isi kartu yang baru saja diproses dari DOM
                    # supaya memori tidak menumpuk tanpa batas di run panjang.
                    self._prune(page, harvested_ids)

                    total = len(self.seen_ids)
                    if new_count:
                        stale = 0
                        self.log(f"    +{new_count:>3} ulasan (total {total})")
                    else:
                        stale += 1
                        self.log(
                            f"    ... tidak ada ulasan baru "
                            f"({stale}/{max_stale}) (total {total})"
                        )

                    if not unlimited and total >= target:
                        self.log(f"  > Target {target} tercapai.")
                        break

                    if stale >= max_stale:
                        self.log(
                            "  > Daftar ulasan sudah mentok — Google tidak memuat "
                            "lebih banyak lagi."
                        )
                        break

                    self._scroll(page, container)
                    self._sleep()
                    self._maybe_long_pause()

            except KeyboardInterrupt:
                self.log("\n  ! Dihentikan manual (Ctrl+C). Data yang sudah masuk aman "
                         "di checkpoint.")
            finally:
                try:
                    context.close()
                    browser.close()
                except Exception:
                    pass

        return self.reviews
