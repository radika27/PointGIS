"""Scraper Google Maps (Playwright, headless Chromium).

Strategi spasial: wilayah dibagi menjadi grid "ubin" (tile). Untuk tiap ubin
peta dibuka pada pusat ubin dengan zoom tetap, lalu kata kunci dicari di dalam
viewport tersebut. Ini mengatasi batas ~120 hasil per pencarian Google Maps dan
membuat sampling merata secara spasial (bukan bias ke pusat kota).

Koordinat diambil langsung dari URL kartu hasil (pola !3d<lat>!4d<lon>), jadi
tidak perlu membuka halaman detail satu per satu.
"""
from __future__ import annotations

import math
import re
import time
from urllib.parse import quote

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from .scrape_osm import KOLOM
from .wilayah import utm_crs

RE_KOORD = re.compile(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)")
RE_ID = re.compile(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)")
RE_RATING = re.compile(r"^(\d[,.]\d)\s*\(([\d.,]+)\)")
RE_RATING2 = re.compile(r"(\d[,.]\d)\s*bintang\s*([\d.,]+)?", re.I)
RE_IKON = re.compile("[- ]")
RE_ANGKA_RATING = re.compile(r"\d[,.]\d.*")
RE_TELP = re.compile(r"(\+62|\b0\d{2,3})[\s\d-]{6,}")
SEP = "·"

JS_KARTU = """
() => Array.from(document.querySelectorAll('a.hfpxzc')).map(a => {
  const card = a.closest('div.Nv2PK') || a.parentElement;
  const rating = card ? card.querySelector('span.MW4etd') : null;
  const ulasan = card ? card.querySelector('span.UY7F9') : null;
  const star = card ? card.querySelector('span[role="img"]') : null;
  return {
    nama: a.getAttribute('aria-label') || '',
    url: a.href,
    rating: rating ? rating.textContent : null,
    ulasan: ulasan ? ulasan.textContent : null,
    star: star ? star.getAttribute('aria-label') : null,
    teks: card ? card.innerText : ''
  };
})
"""


def ubin_wilayah(batas: gpd.GeoDataFrame, ukuran_km: float = 2.0) -> list[tuple[float, float]]:
    """Pusat-pusat ubin (lat, lon) yang beririsan dengan wilayah."""
    utm = utm_crs(*batas.geometry.iloc[0].centroid.coords[0])
    b = batas.to_crs(utm)
    geom = b.geometry.iloc[0]
    minx, miny, maxx, maxy = geom.bounds
    s = ukuran_km * 1000
    pusat = []
    for x in np.arange(minx, maxx + s, s):
        for y in np.arange(miny, maxy + s, s):
            if box(x - s / 2, y - s / 2, x + s / 2, y + s / 2).intersects(geom):
                pusat.append((x, y))
    if not pusat:
        pusat = [geom.centroid.coords[0]]
    g = gpd.GeoSeries(gpd.points_from_xy(*zip(*pusat)), crs=utm).to_crs(4326)
    return [(p.y, p.x) for p in g]


def _zoom_untuk(ukuran_km: float, lat: float) -> int:
    # lebar viewport ~1000px; m/px = 156543*cos(lat)/2^z
    mpp = ukuran_km * 1000 / 1000
    return int(max(12, min(17, round(math.log2(156543 * math.cos(math.radians(lat)) / mpp)))))


def _angka(s) -> float | None:
    if not s:
        return None
    s = re.sub(r"[^\d,.]", "", str(s))
    if not s:
        return None
    # format Indonesia: "1.234" ribuan; "4,5" desimal
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    elif s.count(".") >= 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _parse(item: dict) -> dict | None:
    m = RE_KOORD.search(item["url"])
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    rating = _angka(item.get("rating"))
    ulasan = _angka(item.get("ulasan"))
    if rating is None and item.get("star"):
        m2 = RE_RATING2.search(item["star"])
        if m2:
            rating = _angka(m2.group(1))
            ulasan = _angka(m2.group(2)) if m2.group(2) else ulasan
    teks = RE_IKON.sub(" ", item.get("teks", ""))  # buang ikon font (private-use)
    baris = [b.strip() for b in teks.split("\n") if b.strip() and b.strip() != item["nama"]]
    kategori = alamat = jam = telp = ""
    for b in baris:
        bag = [p.strip() for p in b.split(SEP) if p.strip()]
        if not bag or RE_ANGKA_RATING.fullmatch(bag[0]) or re.match(r"(Tidak ada ulasan|No reviews)", bag[0], re.I):
            continue
        if re.match(r"^(Buka|Tutup|Segera)", bag[0]):
            jam = jam or b.replace(SEP, "-").strip()
            continue
        m_t = RE_TELP.search(b)
        if m_t and not telp:
            telp = m_t.group(0).strip()
        if not kategori and len(bag[0]) < 40 and "Jl" not in bag[0]:
            kategori = bag[0]
            if len(bag) > 1 and not RE_TELP.match(bag[-1]):
                alamat = bag[-1]
    mid = RE_ID.search(item["url"])
    return {
        "nama": item["nama"], "kategori": kategori, "alamat": alamat,
        "rating": rating, "jml_ulasan": ulasan, "telepon": telp or None, "website": None,
        "jam_buka": jam or None, "lat": lat, "lon": lon, "sumber": "Google Maps",
        "id_sumber": mid.group(1) if mid else item["url"].split("?")[0],
        "url": item["url"].split("?")[0],
    }



def _tolak_cookie(page):
    if "consent." not in page.url:
        return
    for teks in ("Tolak semua", "Reject all"):
        tombol = page.get_by_role("button", name=teks)
        if tombol.count():
            tombol.first.click()
            page.wait_for_load_state("domcontentloaded")
            return


def _scroll_feed(page, maks_scroll: int, jeda: float):
    feed = page.locator('div[role="feed"]')
    if not feed.count():
        return
    sebelum = -1
    stagnan = 0
    for _ in range(maks_scroll):
        feed.evaluate("el => el.scrollTo(0, el.scrollHeight)")
        time.sleep(jeda)
        n = page.locator("a.hfpxzc").count()
        if page.get_by_text(re.compile("akhir daftar|end of the list", re.I)).count():
            break
        stagnan = stagnan + 1 if n == sebelum else 0
        if stagnan >= 3:
            break
        sebelum = n


def scrape_gmaps(keyword: str, batas: gpd.GeoDataFrame, ukuran_ubin_km: float = 2.0,
                 maks_scroll: int = 15, jeda: float = 1.2, headless: bool = True,
                 log=print, stop=lambda: False) -> pd.DataFrame:
    from playwright.sync_api import sync_playwright

    pusat = ubin_wilayah(batas, ukuran_ubin_km)
    log(f"Google Maps: {len(pusat)} ubin pencarian ({ukuran_ubin_km} km)")
    hasil: dict[str, dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        ctx = browser.new_context(locale="id-ID", viewport={"width": 1000, "height": 900},
                                  geolocation=None)
        page = ctx.new_page()
        for i, (lat, lon) in enumerate(pusat, 1):
            if stop():
                log("Dihentikan oleh pengguna")
                break
            z = _zoom_untuk(ukuran_ubin_km, lat)
            url = f"https://www.google.com/maps/search/{quote(keyword)}/@{lat:.6f},{lon:.6f},{z}z?hl=id"
            try:
                for coba in range(3):
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        break
                    except Exception:
                        if coba == 2:
                            raise
                        time.sleep(3)
                _tolak_cookie(page)
                try:
                    page.wait_for_selector('div[role="feed"], a.hfpxzc, h1', timeout=15000)
                except Exception:
                    pass
                _scroll_feed(page, maks_scroll, jeda)
                items = page.evaluate(JS_KARTU)
                # hasil tunggal -> halaman detail tempat
                if not items and "/maps/place/" in page.url:
                    h1 = page.locator("h1").first
                    items = [{"nama": h1.inner_text() if h1.count() else keyword, "url": page.url,
                              "rating": None, "ulasan": None, "star": None, "teks": ""}]
                baru = 0
                for it in items:
                    r = _parse(it)
                    if r and r["id_sumber"] not in hasil:
                        hasil[r["id_sumber"]] = r
                        baru += 1
                log(f"  ubin {i}/{len(pusat)}: {len(items)} kartu, {baru} baru (total {len(hasil)})")
            except Exception as e:  # satu ubin gagal tidak menghentikan semua
                log(f"  ubin {i}/{len(pusat)} gagal: {e.__class__.__name__}: {str(e)[:120]}")
        browser.close()
    return pd.DataFrame(list(hasil.values()), columns=KOLOM)
