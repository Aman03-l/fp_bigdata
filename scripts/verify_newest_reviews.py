"""Verifikasi: apakah ulasan tersimpan per RS memang 10 TERBARU dari Google Maps?

Membandingkan 10 tanggal teratas di DB dengan 10 tanggal teratas yang tampil di
Google Maps (headed + sortir Terbaru). Ini pembuktian nyata syarat
"ulasan dasar diambil dari yang terbaru".
"""
from __future__ import annotations

import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg2
from playwright.sync_api import sync_playwright

import scrape_all_real_maps as S
from env_utils import get_db_config

WIB = timezone(timedelta(hours=7))
PROFILE = S.DEFAULT_PROFILE_DIR

# Uji 3 RS yang berbeda karakter (banyak ulasan, sedang, sedikit)
TEST_NAMES = ["RSUD Dr. Soetomo", "RS Jiwa Menur", "RSIA Ferina"]

conn = psycopg2.connect(**get_db_config())
cur = conn.cursor()

print("=" * 78)
print("VERIFIKASI: ulasan tersimpan vs 10 terbaru di Google Maps")
print("=" * 78)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        user_data_dir=str(PROFILE),
        headless=False,
        args=["--window-position=-2400,-2400", "--window-size=1400,950"],
        locale="id-ID",
        viewport={"width": 1366, "height": 900},
    )
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    for name in TEST_NAMES:
        hosp = next((h for h in S.HOSPITALS if h["name"] == name), None)
        if not hosp:
            print(f"\n[SKIP] {name} tidak ada di daftar")
            continue

        print(f"\n{'-' * 78}")
        print(f"RS: {name}")
        print(f"{'-' * 78}")

        # --- dari DB ---
        cur.execute(
            """
            SELECT review_date, author, LEFT(text_raw, 40)
            FROM analytics.raw_posts
            WHERE hospital_name = %s AND source = 'google_maps'
            ORDER BY review_date DESC NULLS LAST
            LIMIT 10
            """,
            (name,),
        )
        db_rows = cur.fetchall()
        print(f"\nDB ({len(db_rows)} teratas):")
        for d, a, t in db_rows:
            print(f"   {d} | {(a or '-')[:20]:20} | {(t or '').replace(chr(10), ' ')[:35]}")

        # --- dari Google Maps ---
        page.goto(
            "https://www.google.com/maps/search/" + urllib.parse.quote_plus(hosp["query"]),
            wait_until="domcontentloaded",
            timeout=45000,
        )
        page.wait_for_timeout(4000)
        S._open_reviews_panel(page)
        ok = S._sort_by_newest(page)
        S._load_cards(page, 12)
        live = S._extract_card_reviews(page, name, None)
        live = [r for r in live if len(r["text_raw"]) > 8][:10]

        print(f"\nGoogle Maps LIVE ({len(live)} teratas, sortir={'OK' if ok else 'GAGAL'}):")
        for r in live:
            print(
                f"   {r['review_date']} | {r['author'][:20]:20} | "
                f"{r['text_raw'].replace(chr(10), ' ')[:35]}"
            )

        # --- bandingkan ---
        db_dates = [r[0] for r in db_rows if r[0]]
        live_dates = [r["review_date"] for r in live if r["review_date"]]
        overlap = len(set(db_dates) & set(live_dates))
        print(
            f"\n   overlap tanggal: {overlap}/{min(len(db_dates), len(live_dates))} "
            f"| DB terbaru={max(db_dates) if db_dates else '-'} "
            f"| LIVE terbaru={max(live_dates) if live_dates else '-'}"
        )

    ctx.close()

conn.close()
print("\n" + "=" * 78)
