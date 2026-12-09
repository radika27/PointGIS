"""PointGis — Web scraping POI + analisis spasial wilayah (NiceGUI).

Jalankan:  python app.py   lalu buka http://localhost:8517
"""
from __future__ import annotations

import datetime as dt
import re
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from nicegui import app, run, ui

from geoscrape import analisis as an
from geoscrape import io_data, layout, metode, panduan, peta
from geoscrape.scrape_osm import KOLOM, kata_inti, scrape_osm
from geoscrape.wilayah import cari_wilayah, sub_wilayah

BASE = Path(__file__).parent
OUT = BASE / "output"
WEB = OUT / "web"
WEB.mkdir(parents=True, exist_ok=True)
app.add_static_files("/hasil", str(OUT))
ASET_BAWAAN = BASE / "data" / "aset"
app.add_static_files("/aset", str(ASET_BAWAAN))
LOGO_BAWAAN = ASET_BAWAAN / "logo_radhyka.jpeg"
LOGO_APP = ASET_BAWAAN / "pointgis_logo.png"
# palet warna diambil dari logo PointGis
NAVY, BIRU, LANGIT, CERAH = "#173a5e", "#1d5f96", "#2fa8de", "#0cb4fc"


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:40] or "data"


class Sesi:
    """State per tab browser."""

    def __init__(self):
        self.id = uuid.uuid4().hex[:8]
        self.batas: gpd.GeoDataFrame | None = None
        self.sub: gpd.GeoDataFrame | None = None
        self.nama_wilayah = ""
        self.mentah = pd.DataFrame(columns=KOLOM)
        self.titik: gpd.GeoDataFrame | None = None
        self.lap: dict = {}
        self.hasil: an.HasilAnalisis | None = None
        self.tambahan: dict[str, gpd.GeoDataFrame] = {}
        self.keyword = ""
        self.log: list[str] = []
        self.stop = False
        self.sibuk = False
        self.proses: dict | None = None   # proses utama yang sedang berjalan (untuk indikator loading)
        self.latar = ""                   # tugas latar belakang (mis. cari kecamatan)
        logo = str(LOGO_BAWAAN) if LOGO_BAWAAN.exists() else None
        self.cfg = layout.KonfigLayout(logo_judul=logo, logo_pembuat=logo)

    def catat(self, msg: str):
        self.log.append(f"[{dt.datetime.now():%H:%M:%S}] {msg}")
        self.log = self.log[-400:]


@ui.page("/")
def halaman():
    s = Sesi()
    ui.colors(primary=BIRU, secondary=LANGIT, accent=CERAH, dark=NAVY, positive="#2e9e6b",
              navy=NAVY, langit=LANGIT)
    ui.add_head_html("""
    <style>
      body{background:#f2f7fb;color:#1b2c3f}
      .pg-header{background:linear-gradient(90deg,#132f4c 0%,#173a5e 45%,#1d5f96 100%)!important;border-bottom:3px solid #2fa8de}
      .pg-logo{width:44px;height:44px;border-radius:50%;box-shadow:0 0 0 2px rgba(255,255,255,.35)}
      .border-pg{border-color:#2fa8de!important}
      .bg-pg-soft{background:#e8f4fb}
      .q-tab--active{color:#1d5f96}
      .q-drawer .q-scrollarea__content{width:100%;max-width:100%}
      .tabel-contoh td,.tabel-contoh th{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .pg-hero{background:linear-gradient(120deg,#132f4c 0%,#173a5e 40%,#1d5f96 75%,#2fa8de 100%)}
      .alur-bulat{width:46px;height:46px;border-radius:50%;display:flex;align-items:center;justify-content:center;
        background:rgba(255,255,255,.14);color:#fff;border:2px solid rgba(255,255,255,.45);transition:all .15s}
      .alur-item:hover .alur-bulat{background:#0cb4fc;border-color:#fff;transform:translateY(-2px)}
      .nomor-langkah{width:28px;height:28px;border-radius:50%;background:#173a5e;color:#fff;font-weight:700;
        display:flex;align-items:center;justify-content:center;font-size:14px;flex:none}
      .langkah-kartu{border-top:3px solid #2fa8de;transition:box-shadow .15s,transform .15s}
      .langkah-kartu:hover{box-shadow:0 4px 14px rgba(23,58,94,.18);transform:translateY(-2px)}
      .ikon-bulat{width:36px;height:36px;border-radius:50%;background:#e8f4fb;color:#1d5f96;display:flex;
        align-items:center;justify-content:center;flex:none}
      .gambar-klik{transition:transform .15s,box-shadow .15s}
      .gambar-klik:hover{transform:translateY(-2px);box-shadow:0 4px 14px rgba(23,58,94,.2)}
      .alur-scraping .q-timeline__subtitle{display:none}
      .alur-scraping .q-timeline__title{font-size:13.5px;margin-bottom:0;color:#173a5e}
      .alur-scraping .q-timeline__content{padding-bottom:12px}
      .q-tabs .q-tab__indicator{background:#2fa8de;height:3px}
      .kartu{background:#fff;border-radius:10px;box-shadow:0 1px 4px rgba(23,58,94,.12)}
      .logbox textarea{font-family:Consolas,monospace!important;font-size:11.5px!important}
      .kartu-proses{animation:muncul .25s ease-out}
      @keyframes muncul{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
      iframe.peta{width:100%;height:calc(100vh - 150px);border:0;border-radius:10px}
    </style>""")

    # ------------------------------------------------------------------ header
    with ui.header().classes("items-center pg-header text-white px-4 py-2"):
        ui.button(icon="menu", on_click=lambda: drawer.toggle()).props("flat round color=white").tooltip(
            "Tampilkan/sembunyikan panel kiri")
        ui.image("/aset/pointgis_logo.png").classes("pg-logo")
        with ui.column().classes("gap-0 ml-1"):
            with ui.row().classes("gap-0 items-baseline"):
                ui.label("Point").classes("text-xl font-bold tracking-wide")
                ui.label("Gis").classes("text-xl font-bold tracking-wide").style(f"color:{CERAH}")
            ui.label("Scraping Titik Lokasi + Analisis Spasial Wilayah").classes("text-xs opacity-80")
        ui.space()
        with ui.row().classes("items-center gap-1 bg-white/15 rounded-full px-3 py-1 mr-3") as chip_latar:
            ui.spinner(size="16px", color="light-blue-3")
            lbl_latar = ui.label().classes("text-xs")
        chip_latar.set_visibility(False)
        status = ui.label("Belum ada wilayah").classes("text-sm opacity-90")
    # bilah progres tipis di paling atas layar selama aplikasi bekerja
    bar_atas = ui.linear_progress(show_value=False).props("indeterminate color=light-blue-4 size=4px").classes(
        "fixed top-0 left-0 z-[9999]")
    bar_atas.set_visibility(False)
    # kartu proses melayang (tidak menutupi peta/tabel, jadi pengguna tetap bisa melihat hasil sementara)
    with ui.card().classes("kartu-proses fixed bottom-5 right-5 z-[3000] w-[370px] shadow-2xl "
                           "border-l-4 border-pg gap-2") as kartu_proses:
        with ui.row().classes("items-center no-wrap w-full gap-3"):
            ui.spinner("dots", size="38px", color="primary")
            with ui.column().classes("gap-0 grow"):
                lbl_proses = ui.label().classes("font-bold text-navy leading-tight")
                lbl_waktu = ui.label().classes("text-xs text-gray-500")
        prog = ui.linear_progress(show_value=False, value=0).props("indeterminate rounded color=secondary size=8px")
        lbl_langkah = ui.label().classes("text-xs text-gray-700 break-all leading-snug")
        btn_stop2 = ui.button("Hentikan scraping", icon="stop", color="red",
                              on_click=lambda: hentikan()).props("outline dense size=sm")
    kartu_proses.set_visibility(False)

    def segarkan_status():
        bag = []
        if s.batas is not None:
            bag.append(f"Wilayah: {s.nama_wilayah}")
        if len(s.mentah):
            bag.append(f"Mentah: {len(s.mentah)}")
        if s.titik is not None:
            bag.append(f"Titik bersih: {len(s.titik)}")
        if s.tambahan:
            bag.append(f"Layer tambahan: {len(s.tambahan)}")
        status.text = " · ".join(bag) or "Belum ada wilayah"

    # ------------------------------------------------------------------ panel kiri
    with ui.left_drawer(value=True, fixed=True).props("width=390 bordered").classes("bg-white p-0") as drawer:
        with ui.scroll_area().classes("h-full"):
            with ui.column().classes("p-3 gap-2 w-full"):

                # 1. WILAYAH
                with ui.expansion("1. Wilayah studi", icon="map", value=True).classes("w-full kartu") as exp_wil:
                    inp_wil = ui.input("Nama wilayah", value="Surakarta, Jawa Tengah, Indonesia").classes("w-full")
                    ui.label("Batas diambil dari OpenStreetMap (Nominatim). Kecamatan/kelurahan dipakai "
                             "jika tersedia; jika tidak, unit analisis = grid heksagon.").classes("text-xs text-gray-500")
                    btn_wil = ui.button("Muat batas wilayah", icon="download").classes("w-full")

                # 2. SCRAPING
                with ui.expansion("2. Scraping", icon="travel_explore", value=True).classes("w-full kartu") as exp_scr:
                    inp_kw = ui.input("Kata kunci objek / lokasi", value="warung bakso").classes("w-full")
                    with ui.row().classes("w-full"):
                        cb_gm = ui.checkbox("Google Maps", value=True)
                        cb_osm = ui.checkbox("OpenStreetMap", value=True)
                    sl_ubin = ui.slider(min=1, max=5, step=0.5, value=2).props("label-always")
                    ui.label("Ukuran ubin pencarian Google Maps (km) — makin kecil makin teliti & lama"
                             ).classes("text-xs text-gray-500 -mt-2")
                    num_scroll = ui.number("Maks. scroll per ubin", value=12, min=1, max=40).classes("w-full")
                    sw_rel = ui.switch("Hanya hasil relevan (nama/kategori memuat kata kunci)", value=True)
                    sw_head = ui.switch("Tampilkan browser saat scraping", value=False)
                    with ui.row().classes("w-full"):
                        btn_scrape = ui.button("Mulai scraping", icon="play_arrow", color="primary").classes("grow")
                        btn_stop = ui.button(icon="stop", color="red").props("outline").tooltip("Hentikan")

                # 3. ANALISIS
                with ui.expansion("3. Analisis spasial", icon="analytics").classes("w-full kartu") as exp_an:
                    num_hex = ui.number("Ukuran grid heksagon (m)", value=1000, min=200, max=5000, step=100).classes("w-full")
                    num_rad = ui.number("Radius jangkauan layanan (m)", value=500, min=50, max=5000, step=50).classes("w-full")
                    num_gap = ui.number("Ambang area kurang terlayani (m)", value=1000, min=100, max=10000, step=100).classes("w-full")
                    sw_sub = ui.switch("Pakai batas kecamatan/kelurahan bila ada", value=True)
                    btn_an = ui.button("Jalankan analisis", icon="insights").classes("w-full")

                # 4. ADD DATA
                with ui.expansion("4. Tambah data (Add Data)", icon="add_location_alt").classes("w-full kartu") as exp_add:
                    ui.label("KML, DXF, SHP (.zip atau .shp+.shx+.dbf+.prj sekaligus), GeoJSON, GPKG, "
                             "CSV/XLSX (kolom lat & lon).").classes("text-xs text-gray-500")
                    inp_crs = ui.input("CRS bila file tanpa CRS (mis. DXF)", value="EPSG:32749").classes("w-full")
                    sw_usaha = ui.switch("Jadikan titik untuk dianalisis", value=False)
                    upl = ui.upload(multiple=True, auto_upload=True, label="Pilih / seret file",
                                    max_file_size=200 * 1024 * 1024).classes("w-full")
                    daftar_layer = ui.column().classes("w-full gap-1")

                # 5. EKSPOR
                with ui.expansion("5. Ekspor data", icon="file_download").classes("w-full kartu") as exp_eks:
                    sel_fmt = ui.select({"xlsx": "Excel (.xlsx) — semua tabel + interpretasi",
                                         "csv": "CSV titik lokasi", "geojson": "GeoJSON (.zip)",
                                         "kml": "KML Google Earth (.zip)", "shp": "Shapefile (.zip)",
                                         "gpkg": "GeoPackage (.gpkg, multi-layer)", "dxf": "DXF AutoCAD (.zip, UTM)"},
                                        value="xlsx", label="Format").classes("w-full")
                    btn_eks = ui.button("Unduh", icon="download").classes("w-full")

                # 6. LAYOUT
                with ui.expansion("6. Layout peta siap cetak", icon="print").classes("w-full kartu"):
                    ui.label("Layout gaya BIG diatur lewat card di tab Layout: judul, logo, layer, "
                             "elemen peta, inset provinsi, kertas & skala.").classes("text-xs text-gray-500")
                    ui.button("Buka pengaturan layout", icon="tune",
                              on_click=lambda: setattr(tabs, "value", t_lay)).classes("w-full")

                ui.label("Log proses").classes("text-sm font-bold mt-2")
                log_box = ui.textarea().props("readonly outlined rows=10").classes("w-full logbox")

    # ------------------------------------------------------------------ konten utama
    with ui.tabs().classes("w-full bg-white") as tabs:
        t_pand = ui.tab("Panduan", icon="school")
        t_peta = ui.tab("Peta", icon="public")
        t_tabel = ui.tab("Tabel data", icon="table_chart")
        t_stat = ui.tab("Statistik & interpretasi", icon="query_stats")
        t_lay = ui.tab("Layout", icon="image")
        t_met = ui.tab("Metode & Referensi", icon="menu_book")
    with ui.tab_panels(tabs, value=t_pand).classes("w-full bg-transparent") as tab_panels_ref:
        with ui.tab_panel(t_pand).classes("p-3 panduan"):
            kotak_panduan = ui.column().classes("w-full gap-0 max-w-[1400px] mx-auto")
        with ui.tab_panel(t_peta).classes("p-2"):
            frame = ui.element("iframe").classes("peta kartu")
            frame._props["srcdoc"] = ("<div style='font:16px sans-serif;color:#666;padding:40px'>"
                                      "Mulai dengan <b>1. Wilayah studi → Muat batas wilayah</b> di panel kiri. "
                                      "Belum tahu caranya? Buka tab <b>Panduan</b>.</div>")
        with ui.tab_panel(t_tabel).classes("p-2"):
            lbl_lap = ui.label("").classes("text-sm text-gray-600")
            inp_cari = ui.input("Cari nama…").props("dense clearable").classes("w-72")
            tabel = ui.table(rows=[], columns=[], row_key="fid", pagination=20).classes("w-full kartu")
            inp_cari.bind_value_to(tabel, "filter")
        with ui.tab_panel(t_stat).classes("p-2"):
            stat_box = ui.column().classes("w-full gap-3")
            with stat_box:
                ui.label("Jalankan analisis untuk melihat hasil.").classes("text-gray-500")
        with ui.tab_panel(t_lay).classes("p-2"):
            with ui.row().classes("w-full no-wrap items-start gap-3"):
                # ---------------- card pengaturan isi layout
                with ui.card().classes("kartu w-[430px] min-w-[430px] p-0"):
                    with ui.row().classes("w-full items-center px-4 pt-3"):
                        ui.icon("tune", color="primary")
                        ui.label("Isi layout peta").classes("font-bold text-navy")
                    with ui.scroll_area().classes("w-full h-[calc(100vh-260px)]"):
                        with ui.column().classes("w-full px-3 gap-1"):
                            with ui.expansion("Preset tema", icon="style", value=True).classes("w-full"):
                                with ui.row().classes("w-full items-center no-wrap"):
                                    sel_preset = ui.select(layout.TEMA, value="sebaran", label="Tema").classes("grow")
                                    ui.button("Terapkan", on_click=lambda: terapkan_preset()).props("outline dense")
                                ui.label("Preset hanya mengisi centang layer; judul & elemen tetap.").classes(
                                    "text-xs text-gray-500")
                            with ui.expansion("Teks judul & keterangan", icon="title", value=True).classes("w-full"):
                                ui.input("Judul peta").bind_value(s.cfg, "judul").classes("w-full")
                                ui.input("Subjudul 1 (mis. Kota Magelang)").bind_value(s.cfg, "subjudul").classes("w-full")
                                ui.input("Subjudul 2 (kosong = provinsi otomatis)").bind_value(
                                    s.cfg, "subjudul2").classes("w-full")
                                ui.input("Label titik di legenda").bind_value(s.cfg, "label_titik").classes("w-full")
                                ui.textarea("Sumber data (satu baris per sumber)").bind_value(
                                    s.cfg, "sumber").props("autogrow").classes("w-full")
                                ui.textarea("Catatan (aktifkan elemen Catatan)").bind_value(
                                    s.cfg, "catatan").props("autogrow").classes("w-full")
                            with ui.expansion("Pembuat peta", icon="badge").classes("w-full"):
                                ui.input("Nama pembuat").bind_value(s.cfg, "pembuat").classes("w-full")
                                ui.input("Instansi / organisasi").bind_value(s.cfg, "instansi").classes("w-full")
                                ui.input("Tahun").bind_value(s.cfg, "tahun").classes("w-full")
                            with ui.expansion("Gambar / logo", icon="image", value=True).classes("w-full"):
                                ui.label("PNG/JPG. Logo judul tampil di kiri judul, logo pembuat di kotak pembuat."
                                         ).classes("text-xs text-gray-500")
                                logo_box = ui.row().classes("w-full gap-3")
                                with ui.row().classes("w-full no-wrap gap-2"):
                                    ui.upload(label="Logo judul", auto_upload=True, max_file_size=10 * 1024 * 1024,
                                              on_upload=lambda e: unggah_logo(e, "logo_judul")
                                              ).props('accept=".png,.jpg,.jpeg,.webp" flat bordered').classes("w-1/2")
                                    ui.upload(label="Logo pembuat", auto_upload=True, max_file_size=10 * 1024 * 1024,
                                              on_upload=lambda e: unggah_logo(e, "logo_pembuat")
                                              ).props('accept=".png,.jpg,.jpeg,.webp" flat bordered').classes("w-1/2")
                            with ui.expansion("Isi peta (layer)", icon="layers", value=True).classes("w-full"):
                                for kunci, label in layout.LAYER_ANALISIS.items():
                                    ui.checkbox(label).bind_value(s.cfg, kunci).classes("w-full -my-1")
                                sel_lt = ui.select([], multiple=True, label="Layer tambahan (Add Data)").bind_value(
                                    s.cfg, "layer_tambahan").props("use-chips").classes("w-full")
                                ui.select(layout.BASEMAP, label="Basemap").bind_value(s.cfg, "basemap").classes("w-full")
                                ui.color_input("Warna titik").bind_value(s.cfg, "warna_titik").classes("w-full")
                            with ui.expansion("Elemen layout", icon="dashboard_customize").classes("w-full"):
                                with ui.grid(columns=2).classes("w-full gap-0"):
                                    for kunci, label in layout.ELEMEN.items():
                                        ui.checkbox(label).bind_value(s.cfg, kunci).classes("-my-1")
                                ui.select({"indonesia": "Inset seluruh Indonesia", "provinsi": "Inset zoom provinsi"},
                                          label="Mode diagram lokasi").bind_value(s.cfg, "inset_mode").classes("w-full")
                            with ui.expansion("Data inset provinsi", icon="public").classes("w-full"):
                                lbl_prov = ui.label("Bawaan: 34 provinsi (geoBoundaries/OSM).").classes("text-xs")
                                ui.upload(label="Ganti SHP provinsi (.zip / .shp+.dbf+.shx+.prj / GeoJSON)",
                                          multiple=True, auto_upload=True, max_file_size=200 * 1024 * 1024,
                                          on_multi_upload=lambda e: unggah_provinsi(e)).props("flat bordered").classes("w-full")
                                ui.button("Pakai data bawaan", icon="restart_alt",
                                          on_click=lambda: reset_provinsi()).props("flat dense")
                            with ui.expansion("Kertas & skala", icon="straighten").classes("w-full"):
                                ui.select(["A4", "A3"], label="Ukuran kertas (landscape)").bind_value(
                                    s.cfg, "kertas").classes("w-full")
                                ui.number("Skala 1 : … (0 = otomatis)", min=0, step=5000, format="%.0f").bind_value(
                                    s.cfg, "skala", forward=lambda v: int(v or 0)).classes("w-full")
                    with ui.row().classes("w-full p-3"):
                        btn_lay = ui.button("Buat layout", icon="auto_awesome", color="primary",
                                  on_click=lambda: buat_layout()).classes("w-full")
                # ---------------- pratinjau
                lay_box = ui.column().classes("grow items-center gap-2")
                with lay_box:
                    ui.label("Atur isi layout di card kiri, lalu klik Buat layout.").classes("text-gray-500 mt-8")

    # ------------------------------------------------------------------ tab metode & referensi
    with tab_panels_ref:
        with ui.tab_panel(t_met).classes("p-2"):
            with ui.column().classes("w-full max-w-[1100px] mx-auto gap-2"):
                with ui.card().classes("kartu w-full"):
                    with ui.row().classes("w-full items-center gap-2"):
                        ui.icon("menu_book", size="28px", color="primary")
                        ui.label("Bacaan metode analisis").classes("text-lg font-bold text-navy")
                        ui.space()
                        ui.button("Unduh bacaan (.md)", icon="download",
                                  on_click=lambda: unduh_metode()).props("outline dense")
                    ui.markdown(
                        "Ringkasan setiap metode yang dipakai aplikasi ini, **urut sesuai alur analisis**: "
                        "cara kerja, langkah, rumus, cara membaca hasil, dan **sumber jurnal** (klik link untuk "
                        "membuka). Setelah analisis dijalankan, tiap metode juga menampilkan **perhitungan "
                        "untuk wilayah Anda**. Unduhan berisi semua bagian ini plus daftar pustaka."
                    ).classes("text-sm text-gray-700")
                met_box = ui.column().classes("w-full gap-2")

    BAGIAN = {"wil": exp_wil, "scr": exp_scr, "an": exp_an, "add": exp_add, "eks": exp_eks}

    def buka_bagian(kunci):
        if kunci in ("lay", "met"):
            tabs.value = t_lay if kunci == "lay" else t_met
            return
        for k, e in BAGIAN.items():
            e.value = k == kunci
        drawer.show()
        ui.run_javascript(f"setTimeout(()=>document.getElementById('{BAGIAN[kunci].html_id}')"
                          ".scrollIntoView({behavior:'smooth',block:'start'}),250)")

    with kotak_panduan:
        gambar_ulang_ubin = panduan.panel(lambda: s.batas, sl_ubin, num_scroll, buka_bagian, OUT)

    def render_metode():
        met_box.clear()
        with met_box:
            for i, m in enumerate(metode.METODE, 1):
                with ui.expansion(f"{i}. {m['judul']}", icon=m["ikon"], value=(i == 1)).classes(
                        "w-full kartu").props("header-class='font-semibold text-navy'"):
                    ui.markdown(m["ringkasan"]).classes("text-sm")
                    ui.label("Langkah analisis").classes("font-semibold text-sm mt-1")
                    ui.markdown("\n".join(f"{j}. {l}" for j, l in enumerate(m["langkah"], 1))).classes("text-sm")
                    ui.label("Rumus perhitungan").classes("font-semibold text-sm mt-1")
                    ui.code("\n".join(m["rumus"]), language="text").classes("w-full text-sm")
                    with ui.row().classes("w-full no-wrap items-start gap-2 bg-amber-50 rounded p-2"):
                        ui.icon("lightbulb", color="amber-8")
                        ui.markdown(f"**Cara membaca hasil.** {m['interpretasi']}").classes("text-sm")
                    hit = metode.hitungan(s.hasil, m["kunci"])
                    if hit:
                        with ui.column().classes("w-full gap-0 bg-pg-soft rounded p-2"):
                            ui.label(f"Perhitungan untuk {s.nama_wilayah} ({s.keyword})").classes(
                                "font-semibold text-sm text-navy")
                            ui.markdown("\n".join(f"- {x}" for x in hit)).classes("text-sm")
                    ui.label("Sumber jurnal").classes("font-semibold text-sm mt-1")
                    for sit, url in m["referensi"]:
                        with ui.row().classes("w-full no-wrap items-start gap-2"):
                            ui.icon("article", color="grey-7").classes("mt-1")
                            with ui.column().classes("gap-0 grow"):
                                ui.label(sit).classes("text-sm")
                                ui.link(url, url, new_tab=True).classes("text-xs text-primary break-all")

    def unduh_metode():
        d = OUT / "metode"
        d.mkdir(parents=True, exist_ok=True)
        nama = f"metode_analisis_{slug(s.keyword or 'umum')}_{slug(s.nama_wilayah or 'wilayah')}.md"
        p = d / nama
        p.write_text(metode.ke_markdown(s.hasil, s.nama_wilayah, s.keyword), encoding="utf-8")
        ui.download.file(p)

    render_metode()

    RE_UBIN = re.compile(r"ubin (\d+)/(\d+)")

    def segarkan_proses():
        log_box.value = "\n".join(s.log[-200:])
        chip_latar.set_visibility(bool(s.latar))
        lbl_latar.text = s.latar
        p = s.proses
        kartu_proses.set_visibility(p is not None)
        bar_atas.set_visibility(p is not None)
        if p is None:
            return
        det = int(time.time() - p["mulai"])
        lbl_proses.text = p["judul"]
        lbl_waktu.text = f"Berjalan {det // 60:02d}:{det % 60:02d} — mohon tunggu, aplikasi sedang bekerja"
        baru = s.log[p["log_awal"]:] if p["log_awal"] <= len(s.log) else s.log[-20:]
        lbl_langkah.text = (baru[-1].split("] ", 1)[-1] if baru else "Menyiapkan ...")[:170]
        btn_stop2.set_visibility(p["stop"])
        m = next((RE_UBIN.search(x) for x in reversed(baru) if RE_UBIN.search(x)), None)
        if m:  # scraping Google Maps: progres per ubin
            i, n = int(m.group(1)), int(m.group(2))
            prog.props(remove="indeterminate")
            prog.value = i / n
            lbl_proses.text = f"{p['judul']} — ubin {i}/{n} ({i / n:.0%})"
        else:
            prog.props("indeterminate")

    ui.timer(0.6, segarkan_proses)

    # ------------------------------------------------------------------ helper
    def tampil_peta(html: str):
        f = WEB / f"peta_{s.id}.html"
        f.write_text(html, encoding="utf-8")
        frame._props.pop("srcdoc", None)
        frame._props["src"] = f"/hasil/web/{f.name}?t={time.time():.0f}"
        frame.update()

    def isi_tabel():
        if s.titik is None:
            return
        df = pd.DataFrame(s.titik.drop(columns="geometry"))
        kol = [c for c in ["fid", "nama", "kategori", "alamat", "rating", "jml_ulasan", "jam_buka", "telepon",
                           "unit", "jarak_tetangga_m", "lat", "lon", "sumber"] if c in df]
        df = df[kol].replace({np.nan: None})
        tabel.columns = [{"name": c, "label": c.replace("_", " ").title(), "field": c, "sortable": True,
                          "align": "left"} for c in kol]
        tabel.rows = df.to_dict("records")
        tabel.update()
        lbl_lap.text = " → ".join(f"{k}: {v}" for k, v in s.lap.items())

    def periksa(cond, pesan):
        if not cond:
            ui.notify(pesan, type="warning")
        return cond

    TOMBOL_AKSI = [btn_wil, btn_scrape, btn_an, btn_eks, btn_lay]

    @asynccontextmanager
    async def proses(judul: str, tombol=None, bisa_stop=False):
        """Tandai aplikasi sedang bekerja: kartu loading, bilah progres, tombol aksi dikunci."""
        s.sibuk = True
        s.proses = {"judul": judul, "mulai": time.time(), "stop": bisa_stop, "log_awal": len(s.log)}
        for b in TOMBOL_AKSI:
            if b is not tombol:
                b.disable()
        if tombol is not None:
            tombol.props("loading")
        segarkan_proses()
        try:
            yield
        finally:
            s.sibuk, s.proses = False, None
            for b in TOMBOL_AKSI:
                b.enable()
            if tombol is not None:
                tombol.props(remove="loading")
            segarkan_proses()

    async def sibuk(fn, *a, _judul="Memproses ...", _tombol=None, _stop=False, **kw):
        if s.sibuk:
            ui.notify("Masih ada proses berjalan — tunggu sampai selesai", type="warning")
            return None
        async with proses(_judul, _tombol, _stop):
            try:
                return await run.io_bound(fn, *a, **kw)
            except Exception as e:
                s.catat(f"ERROR: {e}")
                s.catat(traceback.format_exc(limit=2))
                ui.notify(f"Gagal: {e}", type="negative", multi_line=True)
                return None

    # ------------------------------------------------------------------ aksi: wilayah
    async def muat_wilayah():
        nama = inp_wil.value.strip()
        if not periksa(nama, "Isi nama wilayah"):
            return
        s.catat(f"Mencari batas '{nama}' ...")

        def kerja():
            b = cari_wilayah(nama)
            s.catat(f"Batas ditemukan: {b['nama_lengkap'].iloc[0]} (OSM {b['osm_type'].iloc[0]} {b['osm_id'].iloc[0]})")
            return b
        b = await sibuk(kerja, _judul="Mencari batas wilayah", _tombol=btn_wil)
        if b is None:
            return
        s.batas, s.sub = b, None
        s.nama_wilayah = s.batas["nama"].iloc[0]
        s.titik = s.hasil = None
        s.cfg.subjudul = s.nama_wilayah
        tampil_peta(peta.peta_awal(s.batas, s.tambahan))
        gambar_ulang_ubin()
        if tabs.value in (t_pand, "Panduan"):
            tabs.value = t_peta
        segarkan_status()
        ui.notify(f"Batas {s.nama_wilayah} dimuat", type="positive")

        # kecamatan/kelurahan dicari di latar belakang (Overpass bisa lambat) — tidak memblokir scraping
        def cari_sub():
            s.catat("Mencari batas kecamatan/kelurahan di OSM (latar belakang) ...")
            sub = sub_wilayah(b)
            if s.batas is b:
                s.sub = sub
            s.catat(f"Sub-wilayah OSM: {len(sub)} poligon dipakai sebagai unit analisis" if sub is not None else
                    "Sub-wilayah tidak lengkap di OSM → unit analisis memakai grid heksagon")
        s.latar = "Mencari kecamatan/kelurahan di OSM ..."
        try:
            await run.io_bound(cari_sub)
        except Exception as e:
            s.catat(f"Pencarian sub-wilayah gagal: {e}")
        finally:
            s.latar = ""

    # ------------------------------------------------------------------ aksi: scraping
    async def mulai_scrape():
        if not periksa(s.batas is not None, "Muat batas wilayah dulu"):
            return
        kw = inp_kw.value.strip()
        if not periksa(kw, "Isi kata kunci"):
            return
        if not periksa(cb_gm.value or cb_osm.value, "Pilih minimal satu sumber"):
            return
        s.keyword, s.stop = kw, False
        s.cfg.judul = f"Peta Sebaran {kw.title()}"
        s.cfg.label_titik = kw.title()

        def kerja():
            bag = []
            if cb_osm.value:
                try:
                    bag.append(scrape_osm(kw, s.batas, log=s.catat))
                except Exception as e:
                    s.catat(f"OSM gagal: {e}")
            if cb_gm.value:
                from geoscrape.scrape_gmaps import scrape_gmaps
                bag.append(scrape_gmaps(kw, s.batas, ukuran_ubin_km=float(sl_ubin.value),
                                        maks_scroll=int(num_scroll.value), headless=not sw_head.value,
                                        log=s.catat, stop=lambda: s.stop))
            mentah = pd.concat([b for b in bag if len(b)], ignore_index=True) if any(len(b) for b in bag) \
                else pd.DataFrame(columns=KOLOM)
            nm = OUT / f"{slug(kw)}_{slug(s.nama_wilayah)}_{dt.datetime.now():%Y%m%d_%H%M}_mentah.csv"
            mentah.to_csv(nm, index=False, encoding="utf-8-sig")
            s.catat(f"Data mentah disimpan: {nm.name}")
            titik, lap = an.bersihkan(mentah, s.batas, kw, hanya_relevan=sw_rel.value)
            s.catat("Pembersihan: " + ", ".join(f"{k}={v}" for k, v in lap.items()))
            return mentah, titik, lap
        r = await sibuk(kerja, _judul=f"Scraping '{kw}'", _tombol=btn_scrape, _stop=True)
        if not r:
            return
        s.mentah, s.titik, s.lap = r
        isi_tabel()
        segarkan_status()
        ui.notify(f"Scraping selesai: {len(s.titik)} titik bersih", type="positive")
        if len(s.titik):
            await jalankan_analisis()

    def hentikan():
        s.stop = True
        s.catat("Permintaan berhenti dikirim (menunggu ubin aktif selesai)")

    # ------------------------------------------------------------------ aksi: analisis
    async def jalankan_analisis():
        if not periksa(s.titik is not None and len(s.titik) >= 3, "Butuh minimal 3 titik"):
            return
        s.catat("Menjalankan analisis spasial ...")

        def kerja():
            h = an.analisis(s.titik, s.batas, s.sub if sw_sub.value else None, hex_m=float(num_hex.value),
                            radius_layan_m=float(num_rad.value), ambang_jauh_m=float(num_gap.value),
                            keyword=s.keyword)
            html = peta.peta_analisis(h, s.batas, s.keyword or "titik", s.tambahan)
            return h, html
        r = await sibuk(kerja, _judul="Menjalankan analisis spasial", _tombol=btn_an)
        if not r:
            return
        s.hasil, html = r
        s.titik = s.hasil.titik
        tampil_peta(html)
        isi_tabel()
        tampil_statistik()
        render_metode()
        s.catat("Analisis selesai")
        ui.notify("Analisis spasial selesai", type="positive")

    def tampil_statistik():
        h = s.hasil
        stat_box.clear()
        with stat_box:
            with ui.row().classes("w-full gap-3"):
                for judul, nilai, ket in [
                    ("Jumlah titik", f"{h.n}", s.keyword),
                    ("Kepadatan", f"{h.n / h.luas_km2:.2f}", "titik/km²"),
                    ("NNI (R)", f"{h.nni.get('R', float('nan')):.3f}", h.nni.get("pola", "-")),
                    ("Moran's I", f"{h.moran['I']:.3f}", f"p = {h.moran['p']:.3f}"),
                    ("Cakupan layanan", f"{h.persen_cakupan:.1f}%", f"radius {h.param['radius_layan_m']:.0f} m"),
                ]:
                    with ui.card().classes("kartu min-w-[170px]"):
                        ui.label(judul).classes("text-xs text-gray-500")
                        ui.label(nilai).classes("text-2xl font-bold text-primary")
                        ui.label(ket).classes("text-xs")
            with ui.card().classes("kartu w-full"):
                ui.label("Interpretasi analisis wilayah").classes("font-bold")
                for p in h.ringkasan:
                    ui.markdown(f"- {p}")
            u = h.unit.sort_values("jumlah", ascending=False).head(20)
            with ui.row().classes("w-full gap-3 no-wrap"):
                with ui.card().classes("kartu w-1/2"):
                    ui.echart({
                        "title": {"text": f"Jumlah titik per unit ({h.jenis_unit}) — 20 teratas",
                                  "textStyle": {"fontSize": 13}},
                        "tooltip": {}, "grid": {"left": 90, "right": 20},
                        "xAxis": {"type": "value"},
                        "yAxis": {"type": "category", "data": u["nama"].tolist()[::-1]},
                        "series": [{"type": "bar", "data": u["jumlah"].tolist()[::-1],
                                    "itemStyle": {"color": BIRU}}],
                    }).classes("h-96")
                with ui.card().classes("kartu w-1/2"):
                    d = s.titik["jarak_tetangga_m"].dropna() if "jarak_tetangga_m" in s.titik else pd.Series([])
                    if len(d):
                        bins = np.histogram_bin_edges(d, bins=12)
                        cnt, _ = np.histogram(d, bins=bins)
                        ui.echart({
                            "title": {"text": "Distribusi jarak ke titik sejenis terdekat (m)",
                                      "textStyle": {"fontSize": 13}},
                            "tooltip": {}, "xAxis": {"type": "category",
                                                     "data": [f"{bins[i]:.0f}-{bins[i + 1]:.0f}" for i in range(len(cnt))]},
                            "yAxis": {"type": "value"},
                            "series": [{"type": "bar", "data": cnt.tolist(), "itemStyle": {"color": LANGIT}}],
                        }).classes("h-96")
            gi = h.unit["gi_kelas"].value_counts()
            with ui.card().classes("kartu w-full"):
                ui.label("Ringkasan Getis-Ord Gi*").classes("font-bold")
                ui.label(" · ".join(f"{k}: {v} unit" for k, v in gi.items())).classes("text-sm")

    # ------------------------------------------------------------------ aksi: add data
    pending_shp: dict[str, bytes] = {}

    async def unggah_banyak(e):
        files = getattr(e, "files", None) or []
        data = {f.name: await f.read() for f in files}
        await proses_unggahan(data)

    async def proses_unggahan(data: dict[str, bytes]):
        if s.sibuk:
            ui.notify("Masih ada proses berjalan — tunggu sampai selesai", type="warning")
            return
        async with proses(f"Membaca {len(data)} file data"):
            await _proses_unggahan(data)
        # analisis dijalankan setelah status "sibuk" dilepas (sibuk() menolak proses bertumpuk)
        if s.batas is not None:
            if s.hasil is not None or (sw_usaha.value and s.titik is not None and len(s.titik) >= 3):
                await jalankan_analisis()
            else:
                tampil_peta(peta.peta_awal(s.batas, s.tambahan))

    async def _proses_unggahan(data: dict[str, bytes]):
        # kelompokkan komponen shapefile (.shp + pendamping)
        utama = {n: b for n, b in data.items() if Path(n).suffix.lower() in io_data.FORMAT_IMPOR}
        pend = {n: b for n, b in data.items() if Path(n).suffix.lower() in io_data.EKS_SHP - {".shp"}}
        for nama, isi in utama.items():
            stem = Path(nama).stem
            pend_ini = {n: b for n, b in pend.items() if Path(n).stem == stem}
            try:
                layers = await run.io_bound(io_data.baca_layer, nama, isi, inp_crs.value.strip() or None, pend_ini)
            except Exception as ex:
                s.catat(f"Gagal membaca {nama}: {ex}")
                ui.notify(f"{nama}: {ex}", type="negative", multi_line=True)
                continue
            for lnama, g in layers:
                s.catat(f"Layer '{lnama}' dimuat: {len(g)} fitur, tipe {', '.join(g.geom_type.unique())}")
                if sw_usaha.value and set(g.geom_type.unique()) <= {"Point"}:
                    df = pd.DataFrame(g.drop(columns="geometry"))
                    df["lat"], df["lon"] = g.geometry.y.values, g.geometry.x.values
                    for c in KOLOM:
                        if c not in df:
                            df[c] = None
                    if "nama" not in g:
                        cand = next((c for c in g.columns if c.lower() in ("name", "nama", "title")), None)
                        df["nama"] = g[cand] if cand else lnama
                    df["id_sumber"] = df["id_sumber"].fillna(pd.Series(range(len(df))).astype(str).radd(f"{lnama}#"))
                    df["sumber"] = df["sumber"].fillna(f"Impor {nama}")
                    if s.batas is None:
                        ui.notify("Muat batas wilayah dulu untuk menganalisis titik", type="warning")
                        continue
                    s.mentah = df[KOLOM]
                    s.keyword = s.keyword or lnama
                    s.titik, s.lap = an.bersihkan(s.mentah, s.batas, None, hanya_relevan=False)
                    isi_tabel()
                else:
                    s.tambahan[lnama] = g
        render_daftar()
        segarkan_status()

    def render_daftar():
        sel_lt.options = list(s.tambahan)
        s.cfg.layer_tambahan = [n for n in (s.cfg.layer_tambahan or []) if n in s.tambahan]
        sel_lt.update()
        daftar_layer.clear()
        with daftar_layer:
            for nm, g in list(s.tambahan.items()):
                with ui.row().classes("w-full items-center no-wrap"):
                    ui.icon("layers", color="purple")
                    ui.label(f"{nm} ({len(g)})").classes("text-sm grow truncate")
                    ui.button(icon="delete", on_click=lambda nm=nm: hapus_layer(nm)).props("flat dense round")

    async def hapus_layer(nm):
        s.tambahan.pop(nm, None)
        render_daftar()
        segarkan_status()
        if s.hasil is not None:
            await jalankan_analisis()
        elif s.batas is not None:
            tampil_peta(peta.peta_awal(s.batas, s.tambahan))

    upl.on_multi_upload(unggah_banyak)
    upl.on_upload(lambda e: None)

    # ------------------------------------------------------------------ aksi: ekspor
    async def ekspor():
        if not periksa(s.hasil is not None, "Jalankan scraping/analisis dulu"):
            return
        h = s.hasil
        lay = {"titik_lokasi": h.titik, "unit_analisis": h.unit, "batas_wilayah": s.batas,
               "jangkauan_layanan": h.cakupan, "kurang_terlayani": h.kurang_layan,
               "pusat_rata2": h.pusat, "elips_sd": h.elips}
        lay.update({slug(k): v for k, v in s.tambahan.items()})
        nama = f"{slug(s.keyword)}_{slug(s.nama_wilayah)}_{dt.date.today():%Y%m%d}"
        p = await sibuk(io_data.ekspor, lay, sel_fmt.value, OUT / "ekspor", nama, h.crs_utm, h.ringkasan,
                        _judul=f"Menyiapkan file {sel_fmt.value.upper()}", _tombol=btn_eks)
        if p:
            s.catat(f"Ekspor {sel_fmt.value}: {p.name}")
            ui.download.file(p)

    # ------------------------------------------------------------------ aksi: layout
    ASET = OUT / "aset"
    ASET.mkdir(parents=True, exist_ok=True)

    def render_logo():
        logo_box.clear()
        with logo_box:
            for kunci, judul in (("logo_judul", "Judul"), ("logo_pembuat", "Pembuat")):
                p = getattr(s.cfg, kunci)
                with ui.column().classes("items-center gap-0"):
                    if p and Path(p).exists():
                        pp = Path(p).resolve()
                        if pp.parent == ASET_BAWAAN.resolve():
                            url = f"/aset/{pp.name}"
                        else:
                            url = f"/hasil/{pp.relative_to(OUT.resolve()).as_posix()}"
                        ui.image(f"{url}?t={pp.stat().st_mtime:.0f}").classes("w-16 h-16").props("fit=contain")
                        ui.button(f"Hapus logo {judul.lower()}", on_click=lambda k=kunci: hapus_logo(k)).props(
                            "flat dense size=sm color=red")
                    else:
                        ui.icon("hide_image", size="40px", color="grey")
                        ui.label(f"Tanpa logo {judul.lower()}").classes("text-xs text-gray-500")

    async def unggah_logo(e, kunci):
        data = await e.file.read()
        try:
            from io import BytesIO
            from PIL import Image
            im = Image.open(BytesIO(data))
            im.load()
            if max(im.size) > 1600:  # cukup untuk cetak 300 dpi pada kotak judul
                im.thumbnail((1600, 1600))
            p = ASET / f"{s.id}_{kunci}.png"
            im.convert("RGBA").save(p)
        except Exception as ex:
            ui.notify(f"Gambar tidak valid: {ex}", type="negative")
            return
        setattr(s.cfg, kunci, str(p))
        e.sender.reset()
        render_logo()
        ui.notify("Logo dipasang", type="positive")

    def hapus_logo(kunci):
        setattr(s.cfg, kunci, None)
        render_logo()

    def terapkan_preset():
        for k in layout.LAYER_ANALISIS:
            if k != "lyr_batas":
                setattr(s.cfg, k, False)
        for k, v in layout.PRESET[sel_preset.value].items():
            setattr(s.cfg, k, v)
        if s.keyword:
            s.cfg.judul = f"Peta {layout.TEMA[sel_preset.value]} {s.keyword.title()}"
        ui.notify(f"Preset '{layout.TEMA[sel_preset.value]}' diterapkan")

    async def unggah_provinsi(e):
        data = {f.name: await f.read() for f in e.files}
        utama = [n for n in data if Path(n).suffix.lower() in {".zip", ".shp", ".geojson", ".json", ".gpkg", ".kml"}]
        if not utama:
            ui.notify("Unggah .zip/.shp(+pendamping)/GeoJSON/GPKG", type="warning")
            return
        nama = utama[0]
        pend = {n: b for n, b in data.items() if Path(n).stem == Path(nama).stem and n != nama}
        p = ASET / f"{s.id}_provinsi.gpkg"
        async with proses("Membaca SHP provinsi untuk inset"):
            try:
                layers = await run.io_bound(io_data.baca_layer, nama, data[nama], "EPSG:4326", pend)
                g = next(g for _, g in layers if g.geom_type.str.contains("Polygon").any())
            except Exception as ex:
                ui.notify(f"Gagal membaca SHP provinsi: {ex}", type="negative", multi_line=True)
                return
            p.unlink(missing_ok=True)
            await run.io_bound(lambda: io_data._bersih_atribut(g).to_file(p, driver="GPKG", engine="pyogrio"))
        s.cfg.provinsi_shp = str(p)
        prov = layout.baca_provinsi(str(p))
        lbl_prov.text = f"Kustom: {nama} ({len(g)} poligon; contoh nama: {', '.join(prov['PROVINSI'].head(3))})"
        e.sender.reset()
        ui.notify("Data provinsi inset diganti", type="positive")

    def reset_provinsi():
        s.cfg.provinsi_shp = None
        lbl_prov.text = "Bawaan: 34 provinsi (geoBoundaries/OSM)."

    async def buat_layout():
        if not periksa(s.hasil is not None, "Jalankan analisis dulu"):
            return
        from dataclasses import replace
        cfg = replace(s.cfg, layer_tambahan=[n for n in (s.cfg.layer_tambahan or []) if n in s.tambahan])
        s.catat("Membuat layout gaya BIG ...")

        def kerja():
            p = OUT / "layout" / f"layout_{slug(s.keyword)}_{slug(s.nama_wilayah)}_{s.id}_{int(time.time())}"
            return layout.buat_layout(s.hasil, s.batas, cfg, s.nama_wilayah, s.keyword or "titik", p, s.tambahan)
        lay_box.clear()
        with lay_box:
            with ui.column().classes("items-center mt-16 gap-3"):
                ui.spinner("puff", size="64px", color="primary")
                ui.label("Merender layout 300 dpi (PNG + PDF) ...").classes("text-navy font-medium")
                ui.label("Basemap diunduh dulu, biasanya 10–40 detik.").classes("text-xs text-gray-500")
        r = await sibuk(kerja, _judul="Membuat layout peta", _tombol=btn_lay)
        if not r:
            lay_box.clear()
            with lay_box:
                ui.label("Layout gagal dibuat — lihat Log proses.").classes("text-red-700 mt-8")
            return
        png, pdf = r
        lay_box.clear()
        with lay_box:
            ui.image(f"/hasil/layout/{png.name}").classes("w-full max-w-[1300px] kartu")
            with ui.row():
                ui.button("Unduh PNG (300 dpi)", icon="image", on_click=lambda p=png: ui.download.file(p))
                ui.button("Unduh PDF", icon="picture_as_pdf", on_click=lambda p=pdf: ui.download.file(p))
        tabs.value = t_lay
        s.catat(f"Layout selesai: {png.name}")

    btn_wil.on_click(muat_wilayah)
    btn_scrape.on_click(mulai_scrape)
    btn_stop.on_click(hentikan)
    btn_an.on_click(jalankan_analisis)
    btn_eks.on_click(ekspor)
    render_logo()


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="PointGis", port=8517, language="id", reload=False, show=False, favicon=str(ASET_BAWAAN / "pointgis_favicon.png"))
