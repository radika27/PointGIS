"""Tab Panduan interaktif: langkah kerja, cek kebutuhan, cara kerja scraping, contoh output."""
from __future__ import annotations

import math
import platform
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from nicegui import run, ui
from shapely.geometry import Polygon, box

NAVY, BIRU, LANGIT, CERAH = "#173a5e", "#1d5f96", "#2fa8de", "#0cb4fc"

# (judul, ikon, penjelasan, perkiraan waktu, kunci bagian yang dibuka, label tombol)
LANGKAH = [
    ("Tentukan wilayah studi", "map",
     "Ketik nama kota/kabupaten **lengkap dengan provinsi** (mis. *Kota Magelang, Jawa Tengah*), lalu klik "
     "**Muat batas wilayah**. Batas diambil dari OpenStreetMap; kecamatan/kelurahan dicari otomatis di latar.",
     "± 5 detik", "wil", "Buka 1. Wilayah studi"),
    ("Scraping titik lokasi", "travel_explore",
     "Isi **kata kunci** objek (mis. *sekolah dasar*, *apotek*, *warung bakso*), pilih sumber Google Maps "
     "dan/atau OpenStreetMap, atur **ukuran ubin**, lalu **Mulai scraping**. Progres tampil di kartu kanan "
     "bawah dan bisa dihentikan kapan saja.",
     "1–15 menit (tergantung luas & ubin)", "scr", "Buka 2. Scraping"),
    ("Analisis spasial", "analytics",
     "Berjalan **otomatis** setelah scraping. Ubah ukuran heksagon, radius layanan, atau ambang jarak lalu "
     "klik **Jalankan analisis** untuk menghitung ulang. Hasil ada di tab **Peta**, **Tabel data**, dan "
     "**Statistik & interpretasi**.",
     "beberapa detik", "an", "Buka 3. Analisis"),
    ("Tambah data (opsional)", "add_location_alt",
     "Unggah SHP/KML/GeoJSON/DXF/GPKG/CSV sebagai **layer pembanding** (jalan, sungai, batas desa) atau "
     "sebagai **titik yang dianalisis** bila Anda sudah punya data sendiri.",
     "sesuai ukuran file", "add", "Buka 4. Add Data"),
    ("Ekspor data", "file_download",
     "Unduh hasil ke **Excel, CSV, Shapefile, GeoJSON, KML, GeoPackage, atau DXF** untuk diolah lanjut "
     "di QGIS/ArcGIS/AutoCAD.",
     "beberapa detik", "eks", "Buka 5. Ekspor"),
    ("Layout & laporan", "print",
     "Atur isi peta di tab **Layout** (judul, logo, layer, inset, skala) lalu unduh **PNG 300 dpi / PDF**. "
     "Dasar teori dan rumus tiap metode ada di tab **Metode & Referensi**.",
     "10–40 detik per layout", "lay", "Buka tab Layout"),
]

KEBUTUHAN_STATIS = [
    ("wifi", "Koneksi internet stabil",
     "Wajib. Dipakai untuk batas wilayah (Nominatim), data OSM (Overpass), pencarian Google Maps, dan "
     "basemap peta/layout. Koneksi putus di tengah scraping membuat sebagian ubin terlewat."),
    ("memory", "RAM ≥ 4 GB (disarankan 8 GB)",
     "Browser Chromium tanpa layar berjalan di belakang saat scraping, ditambah perhitungan analisis."),
    ("web", "Browser Chromium (Playwright)",
     "Dipasang sekali dengan perintah `python -m playwright install chromium`."),
    ("code", "Python 3.11+ & paket di requirements.txt",
     "NiceGUI, GeoPandas, Playwright, contextily, matplotlib, mapclassify, dll."),
    ("timer", "Waktu & kesabaran",
     "Kota kecil ± 2–5 menit; kabupaten luas bisa > 30 menit dengan ubin kecil. Jangan tutup tab selama proses."),
]

ALUR_SCRAPING = [
    ("map", "Batas wilayah", "Poligon batas diambil dari OpenStreetMap lewat layanan Nominatim."),
    ("grid_view", "Dibagi menjadi ubin",
     "Wilayah dipotong menjadi kotak-kotak (ubin). Google Maps hanya menampilkan ± 120 hasil per pencarian, "
     "jadi wilayah luas harus dicari per bagian agar tidak ada titik yang terlewat."),
    ("travel_explore", "Pencarian per ubin",
     "Browser Chromium tanpa layar membuka Google Maps dengan kata kunci, dipusatkan di tengah tiap ubin "
     "dengan tingkat zoom yang sesuai ukuran ubin."),
    ("swipe_vertical", "Gulir daftar hasil",
     "Daftar hasil digulir otomatis (maks. scroll per ubin) sampai tidak ada hasil baru, dengan jeda agar "
     "tidak membebani server."),
    ("content_paste_search", "Baca setiap kartu",
     "Dari tiap kartu diambil nama, rating, kategori, alamat, dan jam buka. **Koordinat** diambil dari "
     "tautan tempat (`!3d` = lintang, `!4d` = bujur)."),
    ("hub", "Tambah data OpenStreetMap",
     "Query Overpass mencari objek OSM yang namanya/jenisnya cocok dengan kata kunci di dalam batas."),
    ("cleaning_services", "Gabung & bersihkan",
     "Hapus duplikat ID, buang titik di luar batas, saring yang relevan (termasuk sinonim seperti SD/SDN/MI), "
     "dan gabungkan entri OSM–Google yang sama (< 25 m)."),
    ("insights", "Siap dianalisis", "Titik bersih langsung dipakai untuk analisis spasial dan peta."),
]


# ------------------------------------------------------------------ ilustrasi ubin (SVG animasi)
def _demo_poligon() -> Polygon:
    return Polygon([(0.6, 2.2), (2.4, 0.3), (5.6, 0.0), (8.9, 1.1), (10.6, 3.4), (10.1, 6.3), (8.2, 8.4),
                    (5.1, 9.2), (2.6, 8.3), (0.9, 6.4), (0.0, 4.1)])


def ubin_info(batas, ukuran_km: float):
    """Geometri (km, lokal) + daftar kotak ubin yang beririsan dengan wilayah."""
    if batas is not None and len(batas):
        utm = batas.estimate_utm_crs()
        g = batas.to_crs(utm).geometry.union_all()
        from shapely.affinity import scale, translate
        minx, miny, _, _ = g.bounds
        g = scale(translate(g, -minx, -miny), 1 / 1000, 1 / 1000, origin=(0, 0))
        nyata = True
    else:
        g, nyata = _demo_poligon(), False
    minx, miny, maxx, maxy = g.bounds
    s = ukuran_km
    kotak = []
    for x in np.arange(minx, maxx + s, s):          # sama dengan scrape_gmaps.ubin_wilayah
        for y in np.arange(miny, maxy + s, s):
            b = box(x - s / 2, y - s / 2, x + s / 2, y + s / 2)
            if b.intersects(g):
                kotak.append(b)
    return g, kotak, nyata


def svg_ubin(g, kotak, W: int = 340, H: int = 230) -> str:
    """SVG: batas wilayah + ubin yang menyala bergantian dan titik yang 'jatuh' saat ubin dipindai."""
    allg = [g] + kotak
    minx = min(a.bounds[0] for a in allg)
    miny = min(a.bounds[1] for a in allg)
    maxx = max(a.bounds[2] for a in allg)
    maxy = max(a.bounds[3] for a in allg)
    pad = 8
    sk = min((W - 2 * pad) / (maxx - minx), (H - 2 * pad) / (maxy - miny))
    ox = (W - (maxx - minx) * sk) / 2
    oy = (H - (maxy - miny) * sk) / 2

    def P(x, y):
        return ox + (x - minx) * sk, H - (oy + (y - miny) * sk)

    def path(poly):
        d = ""
        for ring in [poly.exterior, *poly.interiors]:
            pts = [P(x, y) for x, y in ring.coords]
            d += "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts) + " Z "
        return d
    polys = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
    d_batas = " ".join(path(p) for p in polys)

    n = len(kotak)
    # urutan pindai seperti scraper: kolom demi kolom
    urut = sorted(range(n), key=lambda i: (round(kotak[i].centroid.x, 3), round(kotak[i].centroid.y, 3)))
    dly = min(0.55, 7.0 / max(n, 1))
    T = n * dly + 2.2
    rng = np.random.default_rng(7)
    rect, pins = [], []
    for k, i in enumerate(urut):
        b = kotak[i]
        x0, y1 = P(b.bounds[0], b.bounds[3])
        x1, y0 = P(b.bounds[2], b.bounds[1])
        t0 = k * dly
        rect.append(f'<rect x="{x0:.1f}" y="{y1:.1f}" width="{x1 - x0:.1f}" height="{y0 - y1:.1f}" '
                    f'class="u" style="animation-delay:{t0:.2f}s"/>')
        inter = b.intersection(g)
        if inter.is_empty:
            continue
        bx0, by0, bx1, by1 = inter.bounds
        for _ in range(int(rng.integers(1, 4))):
            for _try in range(12):
                px, py = rng.uniform(bx0, bx1), rng.uniform(by0, by1)
                from shapely.geometry import Point
                if inter.contains(Point(px, py)):
                    cx, cy = P(px, py)
                    pins.append(f'<g class="p" style="animation-delay:{t0 + 0.15:.2f}s">'
                                f'<path d="M{cx:.1f},{cy:.1f} l-3.6,-6.5 a4.2,4.2 0 1 1 7.2,0 z" fill="{CERAH}" '
                                f'stroke="{NAVY}" stroke-width=".7"/><circle cx="{cx:.1f}" cy="{cy - 8.2:.1f}" '
                                f'r="1.4" fill="#fff"/></g>')
                    break
    return f"""<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" style="display:block">
<style>
 .u{{fill:{LANGIT};fill-opacity:0;stroke:{LANGIT};stroke-width:.8;stroke-dasharray:3 2;
     animation:pindai {T:.2f}s linear infinite}}
 @keyframes pindai{{0%{{fill:{CERAH};fill-opacity:.55;stroke:{NAVY};stroke-dasharray:none;stroke-width:1.6}}
   {100 * dly / T * 1.6:.1f}%{{fill:{LANGIT};fill-opacity:.12;stroke:{LANGIT};stroke-width:.8}}
   92%{{fill-opacity:.12}}100%{{fill-opacity:0}}}}
 .p{{opacity:0;animation:jatuh {T:.2f}s ease-out infinite}}
 @keyframes jatuh{{0%{{opacity:0;transform:translateY(-7px)}}3%{{opacity:1;transform:none}}
   92%{{opacity:1}}100%{{opacity:0}}}}
</style>
<rect width="{W}" height="{H}" rx="8" fill="#f2f7fb"/>
{''.join(rect)}
<path d="{d_batas}" fill="none" stroke="{NAVY}" stroke-width="1.8" stroke-dasharray="7 3 1.5 3"/>
{''.join(pins)}
</svg>"""


def estimasi_detik(n_ubin: int, maks_scroll: int) -> tuple[float, float]:
    """Perkiraan durasi Google Maps (+ OSM) dari pengujian: ± 4 dtk + 0,7 dtk per scroll per ubin."""
    per = 4 + 0.7 * maks_scroll
    inti = n_ubin * per + 40
    return inti * 0.75, inti * 1.4


def _menit(d: float) -> str:
    return f"{d / 60:.0f}" if d >= 90 else f"{d / 60:.1f}".replace(".", ",")


# ------------------------------------------------------------------ cek kebutuhan
LAYANAN = [
    ("Nominatim (batas wilayah)", "https://nominatim.openstreetmap.org/status?format=json"),
    ("Overpass API (data OSM)", "https://overpass-api.de/api/status"),
    ("Google Maps (scraping)", "https://www.google.com/maps"),
    ("Esri basemap (peta & layout)",
     "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer?f=json"),
]


def _cek_url(nama_url):
    import requests
    from .wilayah import UA
    nama, url = nama_url
    t = time.perf_counter()
    try:
        r = requests.get(url, headers=UA, timeout=8, stream=True)
        r.close()
        ms = (time.perf_counter() - t) * 1000
        ok = r.status_code < 500
        return {"nama": nama, "status": ("ok" if ms < 2500 else "lambat") if ok else "gagal",
                "detail": f"HTTP {r.status_code} · {ms:.0f} ms"}
    except Exception as e:
        return {"nama": nama, "status": "gagal", "detail": type(e).__name__}


def cek_kebutuhan(folder_output: Path) -> list[dict]:
    hasil = []
    with ThreadPoolExecutor(4) as ex:
        hasil += list(ex.map(_cek_url, LAYANAN))
    # Chromium Playwright
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            exe = Path(p.chromium.executable_path)
        hasil.append({"nama": "Chromium Playwright", "status": "ok" if exe.exists() else "gagal",
                      "detail": "terpasang" if exe.exists() else "jalankan: python -m playwright install chromium"})
    except Exception as e:
        hasil.append({"nama": "Chromium Playwright", "status": "gagal", "detail": type(e).__name__})
    v = sys.version_info
    hasil.append({"nama": "Python", "status": "ok" if v >= (3, 11) else "lambat",
                  "detail": f"{platform.python_version()} ({platform.system()})"})
    try:
        import psutil
        gb = psutil.virtual_memory().total / 2 ** 30
        hasil.append({"nama": "RAM", "status": "ok" if gb >= 7.5 else "lambat" if gb >= 3.8 else "gagal",
                      "detail": f"{gb:.1f} GB terpasang"})
    except Exception:
        pass
    du = shutil.disk_usage(folder_output)
    gb = du.free / 2 ** 30
    hasil.append({"nama": "Ruang disk output", "status": "ok" if gb >= 2 else "lambat",
                  "detail": f"{gb:.0f} GB kosong"})
    return hasil


IKON_STATUS = {"ok": ("check_circle", "positive"), "lambat": ("error", "warning"), "gagal": ("cancel", "negative"),
               "tunggu": ("hourglass_top", "grey")}


# ------------------------------------------------------------------ UI
def _kartu(extra: str = ""):
    return ui.element("div").classes("kartu p-4 flex flex-col gap-2 " + extra)


def _judul(ikon, teks, ket=""):
    with ui.row().classes("items-center gap-2 no-wrap"):
        ui.icon(ikon, color="primary", size="22px")
        ui.label(teks).classes("text-base font-semibold text-navy")
    if ket:
        ui.label(ket).classes("text-xs text-gray-600 -mt-1 leading-snug")


def panel(ambil_batas, sl_ubin, num_scroll, buka, folder_output: Path):
    """Isi tab Panduan (area lebar). `buka(kunci)` membuka bagian panel kiri / tab terkait."""
    # ---------------- banner + alur kerja yang bisa diklik
    with ui.element("div").classes("w-full pg-hero rounded-xl p-5 flex flex-wrap items-center gap-x-8 gap-y-4"):
        with ui.column().classes("gap-1 grow basis-[320px] max-w-[620px]"):
            ui.label("Panduan & cara kerja PointGis").classes("text-2xl font-bold text-white leading-tight")
            ui.label("Kumpulkan titik lokasi apa pun — sekolah, masjid, apotek, warung, bengkel — dari Google Maps "
                     "dan OpenStreetMap, lalu analisis pola sebarannya per wilayah dan cetak petanya."
                     ).classes("text-sm text-white/90 leading-snug")
            with ui.row().classes("gap-2 mt-1"):
                for ik, t in [("route", "6 langkah"), ("schedule", "± 2–15 menit"), ("download", "9 format ekspor")]:
                    with ui.row().classes("items-center gap-1 rounded-full px-2.5 py-0.5 bg-white/15 text-white"):
                        ui.icon(ik, size="15px")
                        ui.label(t).classes("text-xs")
        with ui.row().classes("items-start gap-1 flex-wrap"):
            for i, (judul, ikon, _t, _w, kunci, lbl) in enumerate(LANGKAH):
                if i:
                    ui.icon("arrow_forward", color="white", size="16px").classes("mt-4 opacity-70")
                with ui.column().classes("items-center gap-1 w-[74px] cursor-pointer alur-item").on(
                        "click", lambda k=kunci: buka(k)):
                    with ui.element("div").classes("alur-bulat"):
                        ui.icon(ikon, size="22px")
                    ui.label(f"{i + 1}. {judul.split(' (')[0]}").classes(
                        "text-[11px] text-white text-center leading-tight")
                    ui.tooltip(lbl)

    with ui.tabs().props("align=left active-color=primary indicator-color=secondary no-caps").classes(
            "w-full text-gray-600 mt-2") as tb:
        t1 = ui.tab("langkah", label="Langkah kerja", icon="route")
        t2 = ui.tab("butuh", label="Kebutuhan", icon="checklist")
        t3 = ui.tab("scrap", label="Cara kerja scraping", icon="travel_explore")
        t4 = ui.tab("output", label="Contoh output (Surakarta)", icon="collections")
    with ui.tab_panels(tb, value=t1).classes("w-full bg-transparent"):

        # ---------------- langkah kerja
        with ui.tab_panel(t1).classes("p-0 pt-2"):
            with ui.element("div").classes("w-full grid gap-3 grid-cols-1 md:grid-cols-2 xl:grid-cols-3"):
                for i, (judul, ikon, teks, waktu, kunci, lbl) in enumerate(LANGKAH):
                    with _kartu("langkah-kartu"):
                        with ui.row().classes("items-center gap-2 no-wrap"):
                            ui.label(str(i + 1)).classes("nomor-langkah")
                            ui.icon(ikon, color="primary", size="24px")
                            ui.label(judul).classes("text-base font-semibold text-navy grow")
                        with ui.row().classes("items-center gap-1"):
                            ui.icon("schedule", size="14px", color="grey")
                            ui.label(waktu).classes("text-xs text-gray-500")
                        ui.markdown(teks).classes("text-sm leading-snug text-gray-700")
                        ui.button(lbl, icon="open_in_new", on_click=lambda k=kunci: buka(k)).props(
                            "no-caps outline size=sm").classes("self-start mt-auto")

        # ---------------- kebutuhan sistem
        with ui.tab_panel(t2).classes("p-0 pt-2"):
            with ui.element("div").classes("w-full grid gap-3 grid-cols-1 lg:grid-cols-[3fr_2fr] items-start"):
                with ui.element("div").classes("grid gap-3 grid-cols-1 sm:grid-cols-2"):
                    for ikon, judul, teks in KEBUTUHAN_STATIS:
                        with _kartu():
                            with ui.row().classes("items-center gap-2 no-wrap"):
                                with ui.element("div").classes("ikon-bulat"):
                                    ui.icon(ikon, size="20px")
                                ui.label(judul).classes("text-sm font-semibold text-navy")
                            ui.markdown(teks).classes("text-xs text-gray-600 leading-snug")
                with _kartu("border-l-4 border-pg"):
                    with ui.row().classes("w-full items-center no-wrap"):
                        _judul("network_check", "Cek perangkat & jaringan")
                        ui.space()
                        btn = ui.button("Cek sekarang", icon="play_arrow").props("no-caps size=sm no-wrap").classes("shrink-0")
                    ui.label("Menguji koneksi ke layanan yang dipakai PointGis dan memeriksa perangkat ini."
                             ).classes("text-xs text-gray-600")
                    kotak_cek = ui.column().classes("w-full gap-1")

            async def jalankan_cek():
                btn.props("loading")
                kotak_cek.clear()
                with kotak_cek:
                    with ui.row().classes("items-center gap-2"):
                        ui.spinner(size="18px", color="secondary")
                        ui.label("Menghubungi layanan & memeriksa perangkat ...").classes("text-xs")
                try:
                    hasil = await run.io_bound(cek_kebutuhan, folder_output)
                finally:
                    btn.props(remove="loading")
                kotak_cek.clear()
                with kotak_cek:
                    for h in hasil:
                        ik, wr = IKON_STATUS[h["status"]]
                        with ui.row().classes("w-full no-wrap items-center gap-2 border-b border-gray-100 py-0.5"):
                            ui.icon(ik, color=wr, size="18px")
                            ui.label(h["nama"]).classes("text-sm grow")
                            ui.label(h["detail"]).classes("text-xs text-gray-500")
                    gagal = [h for h in hasil if h["status"] == "gagal"]
                    ui.label("Semua siap — aplikasi bisa dipakai." if not gagal else
                             f"{len(gagal)} kebutuhan belum terpenuhi — periksa koneksi/instalasi.").classes(
                        "text-sm font-semibold mt-1 " + ("text-positive" if not gagal else "text-negative"))
            btn.on_click(jalankan_cek)

        # ---------------- cara kerja scraping
        with ui.tab_panel(t3).classes("p-0 pt-2"):
            with ui.element("div").classes("w-full grid gap-3 grid-cols-1 lg:grid-cols-[3fr_2fr] items-start"):
                with ui.column().classes("gap-3 items-stretch"):
                    with _kartu():
                        _judul("grid_view", "Simulasi pemindaian ubin",
                               "Kotak menyala = ubin yang sedang dicari di Google Maps; pin = titik yang ditemukan.")
                        gambar = ui.html("", sanitize=False).classes("w-full rounded-lg overflow-hidden")
                        info = ui.label().classes("text-sm text-navy font-medium")
                        with ui.row().classes("w-full items-center no-wrap gap-3"):
                            ui.label("Ukuran ubin (km)").classes("text-sm whitespace-nowrap")
                            ui.slider(min=1, max=5, step=0.5).bind_value(sl_ubin, "value").props(
                                "label color=secondary markers").classes("grow")
                        ui.label("Slider ini terhubung ke pengaturan 2. Scraping di panel kiri. Ubin kecil = lebih "
                                 "teliti tetapi lebih lama.").classes("text-xs text-gray-500 -mt-1")
                    with _kartu():
                        _judul("content_paste_search", "Data yang dibaca dari satu kartu hasil",
                               "Setiap kartu di daftar Google Maps diubah menjadi satu baris data + koordinat.")
                        ui.html(KARTU_CONTOH, sanitize=False).classes("w-full")

                with _kartu():
                    _judul("account_tree", "Alur lengkap")
                    with ui.timeline(side="right", color="secondary").props("dense layout=dense").classes(
                            "w-full alur-scraping"):
                        for ikon, judul, teks in ALUR_SCRAPING:
                            with ui.timeline_entry(title=judul, icon=ikon):
                                ui.markdown(teks).classes("text-xs leading-snug text-gray-700")
                    with ui.row().classes("w-full no-wrap items-start gap-2 bg-amber-50 rounded p-2"):
                        ui.icon("gavel", color="amber-9", size="18px")
                        ui.label("Gunakan untuk riset/non-komersial, hanya data publik, dengan jeda wajar "
                                 "antarpermintaan. Patuhi ketentuan layanan sumber data dan cantumkan sumbernya "
                                 "di peta/laporan.").classes("text-xs text-gray-700 leading-snug")

            def gambar_ulang():
                batas = ambil_batas()
                g, kotak, nyata = ubin_info(batas, float(sl_ubin.value))
                gambar.content = svg_ubin(g, kotak, W=620, H=360)
                lo, hi = estimasi_detik(len(kotak), int(num_scroll.value or 12))
                info.text = (f"{'Wilayah aktif' if nyata else 'Contoh wilayah'}: {len(kotak)} ubin × "
                             f"{sl_ubin.value:g} km → perkiraan {_menit(lo)}–{_menit(hi)} menit")
            sl_ubin.on_value_change(lambda _: gambar_ulang())
            num_scroll.on_value_change(lambda _: gambar_ulang())
            gambar_ulang()

        # ---------------- contoh output (Surakarta)
        with ui.tab_panel(t4).classes("p-0 pt-2"):
            panel_output()
    return gambar_ulang


CONTOH = Path(__file__).resolve().parent.parent / "data" / "aset" / "contoh"
LAYOUT_CONTOH = [("sebaran", "Sebaran titik + elips"), ("kepadatan", "Kepadatan per unit"),
                 ("hotspot", "Hotspot Getis-Ord Gi*"), ("kde", "Kepadatan kernel"),
                 ("layanan", "Jangkauan layanan")]
EKSPOR = [("table_view", "Excel (.xlsx)", "semua tabel + interpretasi"), ("description", "CSV", "titik lokasi"),
          ("layers", "Shapefile", "untuk QGIS/ArcGIS"), ("data_object", "GeoJSON", "untuk web"),
          ("public", "KML", "Google Earth"), ("storage", "GeoPackage", "multi-layer"),
          ("architecture", "DXF", "AutoCAD (UTM)"), ("picture_as_pdf", "PNG/PDF", "layout 300 dpi"),
          ("menu_book", "Markdown", "bacaan metode")]


def _angka(v, d=0):
    return f"{v:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def panel_output():
    import json
    try:
        info = json.loads((CONTOH / "ringkasan.json").read_text(encoding="utf-8"))
    except Exception:
        ui.label("Contoh output belum tersedia.").classes("text-sm text-gray-500")
        return
    with ui.dialog() as dlg, ui.card().classes("p-2 max-w-[95vw] gap-1"):
        with ui.row().classes("w-full items-center"):
            judul_dlg = ui.label().classes("font-semibold text-navy grow")
            ui.button(icon="close", on_click=dlg.close).props("flat round dense")
        gbr_dlg = ui.html("", sanitize=False)

    def lihat(url, judul):
        judul_dlg.text = judul
        gbr_dlg.content = (f'<img src="{url}" style="display:block;max-width:90vw;max-height:84vh;'
                           'width:auto;height:auto;border-radius:6px">')
        dlg.open()

    lap = info["laporan"]
    with _kartu("w-full mb-3"):
        ui.markdown(f"Contoh nyata: **{info['objek']}** di **{info['wilayah']}** "
                    f"(luas {_angka(info['luas_km2'], 2)} km²). Dari {_angka(lap['mentah'])} data mentah "
                    f"tersisa **{_angka(info['n'])} titik bersih** setelah disaring. Klik gambar untuk memperbesar."
                    ).classes("text-sm leading-snug")
        with ui.row().classes("items-center gap-1 text-xs flex-wrap"):
            for i, (lbl, v) in enumerate([("data mentah", lap["mentah"]), ("di dalam batas", lap["dalam_wilayah"]),
                                           ("relevan", lap["relevan"]), ("final (tanpa duplikat)", lap["final"])]):
                if i:
                    ui.icon("arrow_forward", size="16px", color="grey")
                ui.label(f"{_angka(v)} {lbl}").classes("rounded-full px-2.5 py-1 font-medium " + (
                    "bg-primary text-white" if i == 3 else "bg-pg-soft text-navy"))

    with ui.element("div").classes("w-full grid gap-3 grid-cols-1 xl:grid-cols-[3fr_2fr] items-start"):
        with _kartu():
            _judul("public", "1. Peta interaktif (tab Peta)",
                   "Zoom/geser, nyalakan-matikan layer, klik titik untuk melihat nama, rating, alamat, dan link.")
            url = "/aset/contoh/peta_interaktif.jpg"
            ui.image(url).classes("w-full rounded-lg cursor-pointer gambar-klik").on(
                "click", lambda: lihat(url, f"Peta interaktif — {info['objek']} {info['wilayah']}"))
        with ui.column().classes("gap-3 items-stretch"):
            with _kartu():
                _judul("table_chart", "2. Tabel data (tab Tabel data)",
                       f"Setiap titik punya {len(info['kolom'])} kolom atribut, bisa dicari & diurutkan.")
                kolom = [c for c in ("nama", "kategori", "rating", "sumber") if c in info["tabel"][0]]
                with ui.element("table").classes("w-full text-xs border-collapse table-fixed tabel-contoh"):
                    with ui.element("tr").classes("bg-pg-soft text-navy"):
                        lebar = {"nama": "38%", "kategori": "30%", "rating": "12%", "sumber": "20%"}
                        for c in kolom:
                            with ui.element("th").classes("text-left px-2 py-1").style(f"width:{lebar[c]}"):
                                ui.label(c)
                    for r in info["tabel"][:6]:
                        with ui.element("tr").classes("border-b border-gray-100"):
                            for c in kolom:
                                with ui.element("td").classes("px-2 py-1").props(f'title="{r[c]}"'):
                                    ui.label(str(r[c])).classes("truncate")
                with ui.row().classes("w-full gap-1 flex-wrap"):
                    for c in info["kolom"]:
                        ui.label(c).classes("text-[11px] bg-gray-100 rounded px-1.5")
            with _kartu():
                _judul("query_stats", "3. Statistik & interpretasi",
                       "Angka kunci, grafik, dan narasi otomatis yang siap dikutip.")
                with ui.element("div").classes("grid gap-2 grid-cols-2 sm:grid-cols-4"):
                    for lbl, v, ket in [("NNI (R)", _angka(info["nni"], 3), info["pola"].split(" ")[0]),
                                        ("Moran's I", _angka(info["moran"], 3), f"p = {_angka(info['moran_p'], 3)}"),
                                        ("Hotspot Gi*", str(info["hotspot"]), "unit signifikan"),
                                        ("Cakupan 500 m", f"{_angka(info['cakupan'], 1)}%", "luas wilayah")]:
                        with ui.column().classes("gap-0 bg-pg-soft rounded-lg p-2"):
                            ui.label(lbl).classes("text-[11px] text-gray-600")
                            ui.label(v).classes("text-xl font-bold text-primary leading-tight")
                            ui.label(ket).classes("text-[11px] text-gray-600")
                ui.label("“" + info["narasi"][1] + "”").classes("text-xs italic text-gray-700 leading-snug")

    with _kartu("w-full mt-3"):
        _judul("print", "4. Layout peta siap cetak (tab Layout)",
               "Gaya BIG, A4/A3, PNG 300 dpi + PDF. Lima tema bisa dipilih dari data yang sama.")
        with ui.element("div").classes("w-full grid gap-3 grid-cols-2 md:grid-cols-3 xl:grid-cols-5"):
            for k, lbl in LAYOUT_CONTOH:
                u = f"/aset/contoh/layout_{k}.jpg"
                with ui.column().classes("gap-1 cursor-pointer gambar-klik").on(
                        "click", lambda u=u, lbl=lbl: lihat(u, f"Layout — {lbl}")):
                    ui.image(u).classes("w-full rounded border border-gray-200").props("fit=contain ratio=1.414")
                    ui.label(lbl).classes("text-xs text-center w-full text-navy font-medium")

    with _kartu("w-full mt-3"):
        _judul("file_download", "5. File ekspor",
               "Satu klik dari bagian 5. Ekspor di panel kiri dan dari tab Layout/Metode.")
        with ui.element("div").classes("w-full grid gap-2 grid-cols-3 md:grid-cols-5 xl:grid-cols-9"):
            for ikon, nama_f, ket in EKSPOR:
                with ui.column().classes("items-center gap-0 bg-pg-soft rounded-lg py-2 px-1"):
                    ui.icon(ikon, color="primary", size="22px")
                    ui.label(nama_f).classes("text-xs font-semibold text-navy")
                    ui.label(ket).classes("text-[10.5px] text-gray-600 text-center leading-tight")


KARTU_CONTOH = f"""
<div style="font:12px/1.35 Roboto,Arial,sans-serif;border:1px solid #d6e6f2;border-radius:10px;padding:8px 10px;
            background:#fff;position:relative">
 <div style="display:flex;gap:6px;align-items:center">
   <span style="font-weight:700;color:{NAVY};font-size:13px">SD Negeri Contoh 1</span>
   <span style="margin-left:auto;background:{NAVY};color:#fff;border-radius:4px;padding:0 5px;font-size:10px">nama</span>
 </div>
 <div style="display:flex;gap:6px;align-items:center;margin-top:2px">
   <span style="color:#b26a00">4,7 ★★★★★</span>
   <span style="margin-left:auto;background:#b26a00;color:#fff;border-radius:4px;padding:0 5px;font-size:10px">rating</span>
 </div>
 <div style="display:flex;gap:6px;align-items:center;margin-top:2px;color:#555">
   <span>Sekolah Dasar · Jl. Pemuda No. 12</span>
   <span style="margin-left:auto;background:{BIRU};color:#fff;border-radius:4px;padding:0 5px;font-size:10px;
         white-space:nowrap">kategori · alamat</span>
 </div>
 <div style="display:flex;gap:6px;align-items:center;margin-top:2px;color:#2e7d32">
   <span>Buka · Tutup pukul 13.00</span>
   <span style="margin-left:auto;background:#2e7d32;color:#fff;border-radius:4px;padding:0 5px;font-size:10px">jam buka</span>
 </div>
 <div style="margin-top:6px;padding:5px 6px;background:#f2f7fb;border-radius:6px;font:11px Consolas,monospace;
             color:#555;word-break:break-all">…/maps/place/SD+Negeri+Contoh+1/data=…<b style="color:{CERAH};
   background:{NAVY};border-radius:3px;padding:0 2px">!3d-7.4781</b><b style="color:#fff;background:{BIRU};
   border-radius:3px;padding:0 2px">!4d110.2177</b>…</div>
 <div style="font-size:11px;margin-top:3px;color:{NAVY}">→ <b>lintang −7,4781 · bujur 110,2177</b>
   (koordinat titik di peta)</div>
</div>"""
