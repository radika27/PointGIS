"""Layout peta tematik siap cetak bergaya BIG (Badan Informasi Geospasial).

Susunan: muka peta di kiri dengan grid geografis (derajat-menit-detik) di empat
sisi dan bingkai ganda; panel informasi di kanan berupa kotak bertumpuk:
judul (+logo), skala & orientasi, keterangan proyeksi, legenda, diagram lokasi
(inset provinsi se-Indonesia), statistik, sumber data, catatan, pembuat (+logo).
Setiap layer dan elemen dipilih pengguna lewat KonfigLayout.
"""
from __future__ import annotations

import datetime as dt
import math
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from pyproj import Transformer  # noqa: E402

from .analisis import HasilAnalisis  # noqa: E402

BASE = Path(__file__).resolve().parent.parent
PROVINSI_DEFAULT = BASE / "data" / "provinsi" / "batas_provinsi_indonesia.shp"

TEMA = {
    "sebaran": "Sebaran Titik",
    "kepadatan": "Kepadatan per Unit",
    "kde": "Kepadatan Kernel",
    "hotspot": "Hotspot Getis-Ord Gi*",
    "layanan": "Jangkauan Layanan",
}
# preset layer untuk tiap tema (dipakai tombol preset di card layout)
PRESET = {
    "sebaran": {"lyr_titik": True, "lyr_elips": True},
    "kepadatan": {"lyr_titik": True, "lyr_kepadatan": True},
    "kde": {"lyr_titik": True, "lyr_kde": True},
    "hotspot": {"lyr_titik": True, "lyr_hotspot": True},
    "layanan": {"lyr_titik": True, "lyr_jangkauan": True, "lyr_kurang": True},
}
LAYER_ANALISIS = {
    "lyr_titik": "Titik hasil scraping",
    "lyr_kepadatan": "Kepadatan per unit (choropleth)",
    "lyr_hotspot": "Hotspot Getis-Ord Gi*",
    "lyr_kde": "Kernel density",
    "lyr_jangkauan": "Jangkauan layanan (buffer)",
    "lyr_kurang": "Area kurang terlayani",
    "lyr_elips": "Elips SD & pusat rata-rata",
    "lyr_batas": "Batas wilayah",
}
ELEMEN = {
    "el_grid": "Garis grid koordinat",
    "el_skala": "Skala numerik & batang",
    "el_utara": "Arah utara",
    "el_proyeksi": "Keterangan proyeksi",
    "el_legenda": "Legenda",
    "el_inset": "Diagram lokasi (inset)",
    "el_statistik": "Statistik spasial",
    "el_sumber": "Sumber data",
    "el_catatan": "Catatan",
    "el_pembuat": "Pembuat peta",
}
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
         "Oktober", "November", "Desember"]
WARNA_GI = {"Hotspot 99%": "#b2182b", "Hotspot 95%": "#ef8a62", "Hotspot 90%": "#fddbc7",
            "Tidak signifikan": "#f7f7f7", "Coldspot 90%": "#d1e5f0", "Coldspot 95%": "#67a9cf",
            "Coldspot 99%": "#2166ac"}
UKURAN = {"A4": (11.69, 8.27), "A3": (16.54, 11.69)}
BASEMAP = {"esri_gray": "Esri Light Gray", "osm": "OpenStreetMap", "esri_sat": "Citra satelit Esri",
           "none": "Tanpa basemap"}
WARNA_TAMBAHAN = ["#7b3294", "#008837", "#e66101", "#0571b0", "#ca0020", "#525252"]


@dataclass
class KonfigLayout:
    judul: str = "PETA SEBARAN"
    subjudul: str = ""                 # mis. KOTA MAGELANG
    subjudul2: str = ""                # mis. PROVINSI JAWA TENGAH (otomatis bila kosong)
    kertas: str = "A4"
    skala: int = 0                     # 0 = otomatis
    basemap: str = "esri_gray"
    lyr_batas: bool = True
    lyr_titik: bool = True
    lyr_kepadatan: bool = False
    lyr_hotspot: bool = False
    lyr_kde: bool = False
    lyr_jangkauan: bool = False
    lyr_kurang: bool = False
    lyr_elips: bool = False
    layer_tambahan: list[str] = field(default_factory=list)
    warna_titik: str = "#d7301f"
    label_titik: str = ""
    el_grid: bool = True
    el_skala: bool = True
    el_utara: bool = True
    el_proyeksi: bool = True
    el_legenda: bool = True
    el_inset: bool = True
    inset_mode: str = "indonesia"      # indonesia | provinsi
    el_statistik: bool = True
    el_sumber: bool = True
    el_catatan: bool = False
    el_pembuat: bool = True
    sumber: str = "1. Scraping Google Maps & OpenStreetMap\n2. Batas wilayah: OpenStreetMap\n3. Batas provinsi: geoBoundaries (OSM)"
    catatan: str = ""
    pembuat: str = "Radhyka"
    instansi: str = ""
    tahun: str = field(default_factory=lambda: str(dt.date.today().year))
    logo_judul: str | None = None
    logo_pembuat: str | None = None
    provinsi_shp: str | None = None


# ------------------------------------------------------------------ util
def _dms(v: float, lon: bool) -> str:
    a = abs(v)
    d = int(a)
    m = int(round((a - d) * 60, 6))
    s = round(((a - d) * 60 - m) * 60)
    if s == 60:
        s, m = 0, m + 1
    if m == 60:
        m, d = 0, d + 1
    arah = ("BT" if v >= 0 else "BB") if lon else ("LU" if v >= 0 else "LS")
    return f"{d}°{m:02d}'{s:02d}\" {arah}"


def _interval_dms(rentang_deg: float) -> float:
    for menit in (0.5, 1, 2, 2.5, 5, 10, 15, 30, 60, 120, 300):
        if rentang_deg / (menit / 60) <= 7:
            return menit / 60
    return 5.0


def _bulat(n: float) -> int:
    p = 10 ** math.floor(math.log10(max(n, 1)))
    for kk in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10):
        if kk * p >= n:
            return int(kk * p)
    return int(10 * p)


def _baca_gambar(path):
    if not path or not Path(path).exists():
        return None
    from PIL import Image
    im = Image.open(path)
    punya_alfa = im.mode in ("RGBA", "LA") or "transparency" in im.info
    arr = np.asarray(im.convert("RGBA")).copy()
    if not punya_alfa:  # JPEG: latar (hampir) putih dibuat transparan agar menyatu dengan kotak
        putih = arr[..., :3].min(axis=2)
        # >= 240 transparan penuh (termasuk noise kompresi JPEG), <= 215 buram penuh, di antaranya gradasi halus
        arr[..., 3] = np.clip((240 - putih.astype(int)) * 255 // 25, 0, 255).astype(np.uint8)
    return arr


def _basemap(ax, crs, jenis):
    if jenis == "none":
        return None
    import socket
    import contextily as cx
    sumber = {
        "esri_gray": [(cx.providers.Esri.WorldGrayCanvas, "Esri, HERE, Garmin, © OpenStreetMap contributors")],
        "osm": [(cx.providers.OpenStreetMap.Mapnik, "© OpenStreetMap contributors")],
        "esri_sat": [(cx.providers.Esri.WorldImagery, "Esri, Maxar, Earthstar Geographics")],
    }.get(jenis, [])
    sumber.append((cx.providers.OpenStreetMap.Mapnik, "© OpenStreetMap contributors"))
    lama = socket.getdefaulttimeout()
    socket.setdefaulttimeout(20)  # contextily tidak memberi timeout
    try:
        for src, attr in sumber:
            try:
                cx.add_basemap(ax, crs=crs, source=src, attribution=False)
                return attr
            except Exception:
                continue
        return None
    finally:
        socket.setdefaulttimeout(lama)


def baca_provinsi(path: str | None = None) -> gpd.GeoDataFrame | None:
    """Batas provinsi untuk inset. Default: data/provinsi; bisa diganti SHP BIG milik pengguna."""
    p = Path(path) if path else PROVINSI_DEFAULT
    if not p.exists():
        return None
    g = gpd.read_file(p)
    if g.crs is None:
        g = g.set_crs(4326)
    kol = next((c for c in g.columns if c.upper() in ("PROVINSI", "WADMPR", "NAMOBJ", "PROVINCE", "NAME_1",
                                                         "SHAPENAME", "NAMA", "NAME", "PROVNAME")), None)
    g["PROVINSI"] = g[kol].astype(str) if kol else ""
    return g[["PROVINSI", "geometry"]].to_crs(4326)


def provinsi_wilayah(batas: gpd.GeoDataFrame, prov: gpd.GeoDataFrame | None) -> str:
    if prov is None or prov.empty:
        return ""
    utm = batas.estimate_utm_crs()
    t = gpd.GeoSeries([batas.to_crs(utm).geometry.iloc[0].representative_point()], crs=utm).to_crs(4326).iloc[0]
    hit = prov[prov.covers(t)]
    return hit["PROVINSI"].iloc[0] if len(hit) else ""


class Panel:
    """Kotak-kotak informasi bertumpuk rapat dari atas ke bawah (gaya BIG)."""

    def __init__(self, fig, x0, x1, y_atas, y_bawah, k):
        self.fig, self.x0, self.x1, self.y, self.yb, self.k = fig, x0, x1, y_atas, y_bawah, k

    def kotak(self, tinggi: float, judul: str | None = None):
        ax = self.fig.add_axes([self.x0, self.y - tinggi, self.x1 - self.x0, tinggi])
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_linewidth(0.9)
        ax._tinggi = tinggi
        ax._atas = 1.0
        if judul:
            ax.text(0.5, 1 - 0.009 / tinggi, judul, ha="center", va="top", fontsize=7.6 * self.k, weight="bold")
            ax._atas = 1 - 0.032 / tinggi
        self.y -= tinggi
        return ax

    def sisa(self):
        return self.y - self.yb


def _baris(ax, items, k, fs=6.4, kolom2=0.42):
    """Tulis baris (label, nilai) atau teks tunggal merata di bawah judul kotak."""
    n = max(len(items), 1)
    atas, bawah = ax._atas - 0.008 / ax._tinggi, 0.012 / ax._tinggi
    dy = (atas - bawah) / n
    for i, it in enumerate(items):
        yy = atas - dy * (i + 0.5)
        if isinstance(it, tuple):
            ax.text(0.05, yy, it[0], fontsize=fs * k, va="center")
            ax.text(kolom2, yy, f": {it[1]}", fontsize=fs * k, va="center")
        else:
            ax.text(0.05, yy, it, fontsize=fs * k, va="center")


def _teks_terpusat(fig, ax, kandidat, x0=0.05, x1=0.95, isi_tinggi=0.84, sep_pt=2.6):
    """Pasang blok teks (beberapa baris berbeda ukuran) tepat di tengah area ax[x0..x1] secara
    horizontal dan di tengah tinggi ax secara vertikal. `kandidat` = beberapa alternatif pemenggalan
    baris; dipilih yang menghasilkan huruf terbesar, lalu font dikecilkan persis sampai muat."""
    from matplotlib.offsetbox import AnnotationBbox, TextArea, VPacker
    r = fig.canvas.get_renderer()
    abb = ax.get_window_extent(r)
    aw, ah = (x1 - x0) * abb.width, isi_tinggi * abb.height

    def rakit(baris, s):
        anak = [TextArea(t, textprops=dict(fontsize=fs * s, weight="bold" if b else "normal",
                                           multialignment="center", linespacing=1.12)) for t, fs, b in baris]
        vp = VPacker(children=anak, align="center", pad=0, sep=sep_pt * s)
        vp.set_figure(fig)  # perlu untuk mengukur sebelum dipasang
        return vp

    terbaik = None
    for baris in kandidat:
        bb = rakit(baris, 1.0).get_bbox(r)
        s = min(1.0, aw / bb.width, ah / bb.height)
        if terbaik is None or s > terbaik[0] + 1e-3:
            terbaik = (s, baris)
    s, baris = terbaik
    ab = AnnotationBbox(rakit(baris, s * 0.985), ((x0 + x1) / 2, 0.5), xycoords=ax.transAxes,
                        box_alignment=(0.5, 0.5), frameon=False, pad=0, annotation_clip=False)
    ax.add_artist(ab)


def _logo_kiri(fig, P, hb, W, H, path, porsi_lebar=0.30):
    """Logo persegi di kiri kotak dengan jarak tepi kiri = jarak atas = jarak bawah.
    Mengembalikan batas kiri area teks (fraksi lebar kotak) dan margin kanan."""
    logo = _baca_gambar(path)
    lebar_in = (P.x1 - P.x0) * W
    if logo is None:
        return 0.05, 0.95
    sisi = min(hb * H * 0.80, lebar_in * porsi_lebar)
    pad = (hb * H - sisi) / 2
    la = fig.add_axes([P.x0 + pad / W, P.y + pad / H, sisi / W, sisi / H])
    la.imshow(logo, interpolation="lanczos")
    la.set_aspect("equal", adjustable="box", anchor="C")
    la.axis("off")
    return (2 * pad + sisi) / lebar_in, 1 - pad / lebar_in


# ------------------------------------------------------------------ layout utama
def buat_layout(h: HasilAnalisis, batas: gpd.GeoDataFrame, cfg: KonfigLayout, wilayah: str, keyword: str,
                keluaran: Path, layer_tambahan: dict[str, gpd.GeoDataFrame] | None = None) -> list[Path]:
    crs = h.crs_utm
    bu = batas.to_crs(crs)
    titik = h.titik.to_crs(crs)
    W, H = UKURAN.get(cfg.kertas, UKURAN["A4"])
    k = W / UKURAN["A4"][0]
    fig = plt.figure(figsize=(W, H), dpi=100)
    fig.patch.set_facecolor("white")
    # --- tata letak presisi dalam inci (dikalikan k untuk A3) lalu dikonversi ke fraksi kertas
    def fx(i):
        return i / W

    def fy(i):
        return i / H
    tebal, tipis, tepi = 0.10 * k, 0.16 * k, 0.26 * k      # bingkai luar tebal, bingkai tipis, tepi isi
    for d, lw in ((tebal, 2.2), (tipis, 0.6)):
        fig.add_artist(mpatches.Rectangle((fx(d), fy(d)), 1 - 2 * fx(d), 1 - 2 * fy(d),
                                          transform=fig.transFigure, fill=False, lw=lw))
    c_l, c_r, c_b, c_t = fx(tepi), 1 - fx(tepi), fy(tepi), 1 - fy(tepi)
    p_x0 = c_r - fx(3.35 * k)                              # panel kanan selebar 3,35 inci
    # blok peta: tepi atas/bawah sejajar panel, kanan berjarak 0,1 inci dari panel; lebarnya mengisi sisa
    blk_l, blk_b, blk_w, blk_h = c_l, c_b, p_x0 - fx(0.10 * k) - c_l, c_t - c_b
    fig.add_artist(mpatches.Rectangle((blk_l, blk_b), blk_w, blk_h, transform=fig.transFigure, fill=False, lw=0.9))
    mg = 0.22 * k                                          # pita label koordinat di keempat sisi (inci)

    # ------------------------------------------------ muka peta (mengisi penuh blok, skala menyesuaikan)
    m_l, m_b = blk_l + fx(mg), blk_b + fy(mg)
    m_w, m_h = blk_w - 2 * fx(mg), blk_h - 2 * fy(mg)
    ax = fig.add_axes([m_l, m_b, m_w, m_h])
    w_in, h_in = m_w * W, m_h * H
    minx, miny, maxx, maxy = bu.total_bounds
    cx_, cy_ = (minx + maxx) / 2, (miny + maxy) / 2
    if cfg.skala and cfg.skala > 0:
        skala = int(cfg.skala)
    else:
        skala = _bulat(max((maxx - minx) * 1.1 / (w_in * 0.0254), (maxy - miny) * 1.1 / (h_in * 0.0254)))
    lebar_m, tinggi_m = skala * w_in * 0.0254, skala * h_in * 0.0254
    xl, yl = (cx_ - lebar_m / 2, cx_ + lebar_m / 2), (cy_ - tinggi_m / 2, cy_ + tinggi_m / 2)
    ax.set_xlim(*xl)
    ax.set_ylim(*yl)
    ax.set_aspect("auto")  # rentang x/y sudah dihitung dengan skala yang sama → 1:1 tanpa menyusutkan bingkai
    attrib = _basemap(ax, crs, cfg.basemap)
    ax.set_xlim(*xl)
    ax.set_ylim(*yl)

    leg: list = []
    cbar = None
    if cfg.lyr_kde and h.kde[0] is not None:
        dens, (x0, y0, sel), bw = h.kde
        ext = (x0, x0 + dens.shape[1] * sel, y0 - dens.shape[0] * sel, y0)
        im = ax.imshow(np.ma.masked_invalid(dens), extent=ext, cmap="magma_r", alpha=0.75, zorder=3,
                       interpolation="bilinear")
        cbar = (im, f"Kepadatan kernel (titik/km²), bandwidth {bw:.0f} m")
    if cfg.lyr_kepadatan:
        u = h.unit
        try:
            import mapclassify
            kl = mapclassify.NaturalBreaks(u["kepadatan_km2"], k=min(5, max(2, u["kepadatan_km2"].nunique())))
            bins, idx = [u["kepadatan_km2"].min()] + list(kl.bins), kl.yb
        except Exception:
            bins = list(np.unique(np.quantile(u["kepadatan_km2"], [0, .2, .4, .6, .8, 1])))
            idx = np.clip(np.searchsorted(bins[1:-1], u["kepadatan_km2"], side="right"), 0, len(bins) - 2)
        cmap = plt.get_cmap("YlOrRd", len(bins) - 1)
        u.plot(ax=ax, color=[cmap(i) for i in idx], edgecolor="#666", lw=0.3, alpha=0.8, zorder=4)
        leg.append(("sub", "Kepadatan (titik/km², Natural Breaks)"))
        for i in range(len(bins) - 1):
            leg.append(mpatches.Patch(fc=cmap(i), ec="#666", label=f"{bins[i]:.1f} – {bins[i + 1]:.1f}"))
    if cfg.lyr_hotspot:
        u = h.unit
        u.plot(ax=ax, color=u["gi_kelas"].map(WARNA_GI), edgecolor="#888", lw=0.3, alpha=0.8, zorder=5)
        leg.append(("sub", "Getis-Ord Gi* (tingkat kepercayaan)"))
        for kls, c in WARNA_GI.items():
            if (u["gi_kelas"] == kls).any():
                leg.append(mpatches.Patch(fc=c, ec="#888", label=kls))
    if cfg.lyr_jangkauan and len(h.cakupan):
        h.cakupan.plot(ax=ax, color="#4daf4a", alpha=0.3, zorder=6)
        leg.append(mpatches.Patch(fc="#4daf4a", alpha=0.3, label=f"Jangkauan {h.param['radius_layan_m']:.0f} m"))
    if cfg.lyr_kurang and len(h.kurang_layan):
        h.kurang_layan.plot(ax=ax, facecolor="none", edgecolor="#d7191c", hatch="///", lw=0.6, zorder=7)
        leg.append(mpatches.Patch(fc="none", ec="#d7191c", hatch="///",
                                  label=f"Kurang terlayani (> {h.param['ambang_jauh_m']:.0f} m)"))
    for i, nama in enumerate(cfg.layer_tambahan):
        g = (layer_tambahan or {}).get(nama)
        if g is None or g.empty:
            continue
        w = WARNA_TAMBAHAN[i % len(WARNA_TAMBAHAN)]
        g = g.to_crs(crs)
        tipe = g.geom_type.iloc[0]
        if "Point" in tipe:
            g.plot(ax=ax, color=w, markersize=14 * k, marker="^", edgecolor="white", lw=0.4, zorder=9)
            leg.append(Line2D([], [], marker="^", ls="", mfc=w, mec="white", ms=6, label=nama[:34]))
        elif "Line" in tipe:
            g.plot(ax=ax, color=w, lw=1.1, zorder=8)
            leg.append(Line2D([], [], color=w, lw=1.2, label=nama[:34]))
        else:
            g.plot(ax=ax, facecolor=w, alpha=0.18, edgecolor=w, lw=0.9, zorder=8)
            leg.append(mpatches.Patch(fc=w, alpha=0.3, ec=w, label=nama[:34]))
    if cfg.lyr_batas:
        bu.boundary.plot(ax=ax, color="#222", lw=1.5, ls="-.", zorder=10)
        leg.append(Line2D([], [], color="#222", lw=1.4, ls="-.", label=f"Batas {wilayah}"))
    if cfg.lyr_elips and h.elips is not None:
        h.elips.to_crs(crs).boundary.plot(ax=ax, color="#0570b0", lw=1.2, ls="--", zorder=11)
        h.pusat.to_crs(crs).plot(ax=ax, color="#0570b0", marker="*", markersize=150 * k, edgecolor="k", zorder=13)
        leg.append(Line2D([], [], color="#0570b0", ls="--", label="Elips deviasi standar (1 SD)"))
        leg.append(Line2D([], [], marker="*", ls="", mfc="#0570b0", mec="k", ms=9, label="Pusat rata-rata"))
    if cfg.lyr_titik and len(titik):
        ms = (9 if len(titik) > 150 else 18) * k
        titik.plot(ax=ax, color=cfg.warna_titik, markersize=ms, edgecolor="white", lw=0.4, zorder=12)
        leg.append(Line2D([], [], marker="o", ls="", mfc=cfg.warna_titik, mec="white", ms=6,
                          label=(cfg.label_titik or keyword.title())[:30] + f" ({len(titik)})"))

    # grid geografis derajat-menit-detik di keempat sisi
    tf = Transformer.from_crs(crs, 4326, always_xy=True)
    tb = Transformer.from_crs(4326, crs, always_xy=True)
    lon0, _ = tf.transform(xl[0], sum(yl) / 2)
    lon1, _ = tf.transform(xl[1], sum(yl) / 2)
    _, la0 = tf.transform(sum(xl) / 2, yl[0])
    _, la1 = tf.transform(sum(xl) / 2, yl[1])
    step = _interval_dms(max(lon1 - lon0, la1 - la0))
    lons = np.arange(math.ceil(lon0 / step) * step, lon1, step)
    lats = np.arange(math.ceil(la0 / step) * step, la1, step)
    xt = [tb.transform(v, (la0 + la1) / 2)[0] for v in lons]
    yt = [tb.transform((lon0 + lon1) / 2, v)[1] for v in lats]
    ax.set_xticks(xt)
    ax.set_yticks(yt)
    ax.tick_params(top=True, right=True, labelbottom=False, labelleft=False, direction="in",
                   length=4 * k, width=0.8)
    # label DMS diletakkan manual tepat di tengah pita antara bingkai peta dan bingkai blok
    rend = fig.canvas.get_renderer()
    inv = fig.transFigure.inverted()
    aman = fx(0.03 * k), fy(0.03 * k)
    for x, v in zip(xt, lons):
        f = m_l + (x - xl[0]) / (xl[1] - xl[0]) * m_w
        for yy in (m_b + m_h + fy(mg) / 2, m_b - fy(mg) / 2):
            t = fig.text(f, yy, _dms(v, True), ha="center", va="center", fontsize=6 * k)
            bb = t.get_window_extent(rend).transformed(inv)
            if bb.x0 < m_l - aman[0] or bb.x1 > m_l + m_w + aman[0]:
                t.remove()
    for y, v in zip(yt, lats):
        f = m_b + (y - yl[0]) / (yl[1] - yl[0]) * m_h
        for xx in (m_l - fx(mg) / 2, m_l + m_w + fx(mg) / 2):
            t = fig.text(xx, f, _dms(v, False), ha="center", va="center", fontsize=6 * k, rotation=90)
            bb = t.get_window_extent(rend).transformed(inv)
            if bb.y0 < m_b - aman[1] or bb.y1 > m_b + m_h + aman[1]:
                t.remove()
    if cfg.el_grid:
        ax.grid(ls=(0, (4, 3)), lw=0.45, color="#333", alpha=0.55)
        ax.set_axisbelow(False)
    ax.set_xlabel("")
    ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_lw(1.4)
    if attrib:
        ax.text(0.995, 0.005, f"Basemap: {attrib}", transform=ax.transAxes, ha="right", va="bottom",
                fontsize=4.8 * k, color="#333", zorder=20, bbox=dict(fc="white", ec="none", alpha=0.6, pad=1))

    # ------------------------------------------------ panel kanan
    P = Panel(fig, p_x0, c_r, c_t, c_b, k)
    prov = baca_provinsi(cfg.provinsi_shp)
    nama_prov = provinsi_wilayah(batas, prov)
    sub1 = cfg.subjudul or wilayah
    sub2 = cfg.subjudul2 or (f"Provinsi {nama_prov}" if nama_prov else "")

    n_leg = len(leg) + (2 if cbar else 0)
    n_sumber = len([l for l in cfg.sumber.strip().splitlines() if l.strip()])
    n_cat = len(textwrap.wrap(cfg.catatan, 58))
    tinggi = {
        "judul": 0.15,
        "skala": 0.11 if (cfg.el_skala or cfg.el_utara) else 0,
        "proyeksi": 0.088 if cfg.el_proyeksi else 0,
        "legenda": (0.045 + 0.0205 * n_leg) if cfg.el_legenda and n_leg else 0,
        "inset": 0.17 if cfg.el_inset and prov is not None else 0,
        "statistik": 0.088 if cfg.el_statistik else 0,
        "sumber": (0.04 + 0.0155 * n_sumber) if cfg.el_sumber and n_sumber else 0,
        "catatan": (0.04 + 0.0155 * n_cat) if cfg.el_catatan and n_cat else 0,
        "pembuat": 0.085 if cfg.el_pembuat else 0,
    }
    tersedia = P.sisa()
    kurang = sum(tinggi.values()) - tersedia
    # kecilkan bila tidak muat: hanya kotak yang tetap terbaca saat dipadatkan (batas minimum)
    for kunci, minimum in (("inset", 0.125), ("judul", 0.112), ("skala", 0.092), ("proyeksi", 0.074),
                           ("pembuat", 0.072)):
        if kurang <= 0:
            break
        if tinggi[kunci] > minimum:
            pot = min(kurang, tinggi[kunci] - minimum)
            tinggi[kunci] -= pot
            kurang -= pot
    baris_leg = 0.0205
    if kurang > 0 and tinggi["legenda"]:  # rapatkan baris legenda (min 0.0155)
        pot = min(kurang, (baris_leg - 0.0155) * n_leg)
        tinggi["legenda"] -= pot
        baris_leg -= pot / max(n_leg, 1)
        kurang -= pot
    if kurang > 0 and tinggi["catatan"]:
        kurang -= tinggi["catatan"]
        tinggi["catatan"] = 0
    if kurang > 0 and tinggi["inset"]:  # terakhir: korbankan inset
        tinggi["inset"] = 0
    if kurang < 0:  # ruang lebih -> inset & judul
        lebih = -kurang
        if tinggi["inset"]:
            tinggi["inset"] += lebih * 0.7
            tinggi["judul"] += lebih * 0.3
        else:
            tinggi["judul"] += lebih

    # --- judul (+ logo): logo di kiri, blok teks (judul + subjudul) terpusat vertikal sejajar logo
    a = P.kotak(tinggi["judul"])
    lebar_panel = P.x1 - P.x0
    tx0, tx1 = _logo_kiri(fig, P, tinggi["judul"], W, H, cfg.logo_judul)
    subs = [(t.upper(), 8.4 * k, False) for t in (sub1, sub2) if t]
    kandidat, sudah = [], set()
    for lebar in (60, 40, 32, 28, 24, 21, 18, 15, 13):
        baris = textwrap.wrap(cfg.judul.upper(), lebar) or [""]
        kunci = tuple(baris)
        if len(baris) <= 3 and kunci not in sudah:
            sudah.add(kunci)
            kandidat.append([("\n".join(baris), 13 * k, True)] + subs)
    _teks_terpusat(fig, a, kandidat, tx0, tx1, isi_tinggi=0.84)

    # --- skala & arah utara
    if tinggi["skala"]:
        a = P.kotak(tinggi["skala"])
        box_w_in, box_h_in = lebar_panel * W, tinggi["skala"] * H
        xs = 0.37 if cfg.el_utara else 0.5
        if cfg.el_skala:
            a.text(xs, 0.88, f"SKALA 1 : {skala:,.0f}".replace(",", "."), ha="center", va="top",
                   fontsize=9 * k, weight="bold")
            target = skala * box_w_in * 0.5 * 0.0254
            p10 = 10 ** math.floor(math.log10(target))
            pj = max(n * p10 for n in (1, 2, 5) if n * p10 <= target)
            frac = (pj / skala / 0.0254) / box_w_in
            bx, by, bh = xs - frac / 2, 0.36, 0.09
            for i in range(4):
                a.add_patch(mpatches.Rectangle((bx + i * frac / 4, by), frac / 4, bh,
                                               fc="k" if i % 2 == 0 else "w", ec="k", lw=0.6))
            sat, bagi = ("km", 1000) if pj >= 1000 else ("m", 1)
            for v in (0, pj / 2, pj):
                a.text(bx + frac * v / pj, by + bh + 0.05, f"{v / bagi:g}", ha="center", va="bottom",
                       fontsize=6 * k)
            a.text(xs, by - 0.05, sat, ha="center", va="top", fontsize=6.5 * k)
        if cfg.el_utara:
            xu = 0.84 if cfg.el_skala else 0.5
            dx = 0.16 * box_h_in / box_w_in
            a.add_patch(mpatches.Polygon([[xu, 0.76], [xu - dx, 0.18], [xu, 0.33]], closed=True, fc="k", ec="k"))
            a.add_patch(mpatches.Polygon([[xu, 0.76], [xu + dx, 0.18], [xu, 0.33]], closed=True, fc="w", ec="k"))
            a.text(xu, 0.8, "U", ha="center", va="bottom", fontsize=10 * k, weight="bold")

    # --- proyeksi
    if tinggi["proyeksi"]:
        a = P.kotak(tinggi["proyeksi"])
        a._atas = 1.0
        kode = crs.split(":")[-1]
        zona = f"{int(kode[-2:])} {'S' if kode.startswith('327') else 'N'}" if kode.startswith(("326", "327")) else crs
        _baris(a, [("Sistem Proyeksi", "Transverse Mercator (UTM)"), ("Sistem Grid", "Grid Geografi"),
                   ("Datum Horizontal", "WGS 1984"), ("Zona UTM", f"{zona} ({crs})")], k, fs=6.5)

    # --- legenda
    if tinggi["legenda"]:
        a = P.kotak(tinggi["legenda"], "LEGENDA")
        th = tinggi["legenda"]
        dy = baris_leg / th
        yy = a._atas - 0.006 / th - dy / 2
        for item in leg:
            if isinstance(item, tuple):
                a.text(0.06, yy, item[1], fontsize=6.6 * k, style="italic", weight="bold", va="center")
            else:
                hx = 0.12
                if isinstance(item, mpatches.Patch):
                    a.add_patch(mpatches.Rectangle((hx - 0.045, yy - dy * 0.3), 0.09, dy * 0.6,
                                                   fc=item.get_facecolor(), ec=item.get_edgecolor(),
                                                   hatch=item.get_hatch(), lw=0.6))
                elif item.get_marker() not in (None, "None", ""):
                    a.plot([hx], [yy], marker=item.get_marker(), mfc=item.get_markerfacecolor(),
                           mec=item.get_markeredgecolor(), ms=item.get_markersize() * k, ls="")
                else:
                    a.plot([hx - 0.045, hx + 0.045], [yy, yy], color=item.get_color(), lw=item.get_linewidth(),
                           ls=item.get_linestyle())
                a.text(0.2, yy, item.get_label(), fontsize=6.5 * k, va="center")
            yy -= dy
        if cbar:
            a.text(0.5, yy, cbar[1], ha="center", va="center", fontsize=6.2 * k)
            cax = a.inset_axes([0.08, yy - dy * 1.1, 0.84, dy * 0.45])
            cb = fig.colorbar(cbar[0], cax=cax, orientation="horizontal")
            cb.ax.tick_params(labelsize=5.5 * k, length=2)

    # --- diagram lokasi
    if tinggi["inset"]:
        a = P.kotak(tinggi["inset"], "DIAGRAM LOKASI")
        th = tinggi["inset"]
        ket_h = 0.02 / th
        ins = a.inset_axes([0.04, ket_h + 0.01, 0.92, a._atas - ket_h - 0.03])
        b4 = batas.to_crs(4326)
        if cfg.inset_mode == "provinsi" and nama_prov:
            fx0, fy0, fx1, fy1 = prov[prov["PROVINSI"] == nama_prov].total_bounds
            pad = max(fx1 - fx0, fy1 - fy0) * 0.12
        else:
            fx0, fy0, fx1, fy1, pad = 94.8, -11.2, 141.2, 6.2, 0
        box_w = lebar_panel * W * 0.92
        box_h = th * H * (a._atas - ket_h - 0.03)
        rw, rh = fx1 - fx0 + 2 * pad, fy1 - fy0 + 2 * pad
        cxx, cyy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
        if rw / rh > box_w / box_h:
            rh = rw * box_h / box_w
        else:
            rw = rh * box_w / box_h
        ins.set_facecolor("#cfe8f7")
        prov.plot(ax=ins, color="#f4f0e1", edgecolor="#8a8a8a", lw=0.25)
        if nama_prov:
            prov[prov["PROVINSI"] == nama_prov].plot(ax=ins, color="#ffd166", edgecolor="#444", lw=0.5)
        b4.plot(ax=ins, color="#d7301f", edgecolor="#d7301f", lw=0.8)
        if cfg.inset_mode != "provinsi" or not nama_prov:
            bx0, by0, bx1, by1 = b4.total_bounds
            r = 0.9
            ins.add_patch(mpatches.Rectangle(((bx0 + bx1) / 2 - r, (by0 + by1) / 2 - r), 2 * r, 2 * r,
                                             fill=False, ec="#d7301f", lw=1.1))
        else:
            from shapely.geometry import box as sbox
            jendela = sbox(cxx - rw / 2, cyy - rh / 2, cxx + rw / 2, cyy + rh / 2)
            for _, rr in prov[prov.intersects(jendela)].iterrows():
                p_ = rr.geometry.intersection(jendela).representative_point()
                ins.text(p_.x, p_.y, rr["PROVINSI"], fontsize=4.8 * k, ha="center", va="center", color="#333", clip_on=True)
        ins.set_xlim(cxx - rw / 2, cxx + rw / 2)
        ins.set_ylim(cyy - rh / 2, cyy + rh / 2)
        ins.set_xticks([])
        ins.set_yticks([])
        ins.set_xlabel("")
        ins.set_ylabel("")
        yk = ket_h * 0.55
        if nama_prov:
            a.add_patch(mpatches.Rectangle((0.05, yk - ket_h * 0.25), 0.035, ket_h * 0.5, fc="#ffd166", ec="#444", lw=0.4))
            a.text(0.095, yk, f"Provinsi {nama_prov}", fontsize=5.6 * k, va="center")
        a.add_patch(mpatches.Rectangle((0.58, yk - ket_h * 0.25), 0.035, ket_h * 0.5, fc="#d7301f", ec="#d7301f", lw=0.4))
        a.text(0.625, yk, "Wilayah kajian", fontsize=5.6 * k, va="center")

    # --- statistik
    if tinggi["statistik"]:
        a = P.kotak(tinggi["statistik"], "STATISTIK SPASIAL")
        st = [("Jumlah titik", f"{h.n}"), ("Luas", f"{h.luas_km2:.2f} km²"),
              ("Kepadatan", f"{h.n / h.luas_km2:.2f}/km²")]
        if "R" in h.nni:
            st.append(("NNI (R)", f"{h.nni['R']:.3f}"))
            st.append(("Pola", h.nni["pola"].split(" ")[0]))
        if h.moran.get("I") == h.moran.get("I"):
            st.append(("Moran's I", f"{h.moran['I']:.3f} (p={h.moran['p']:.3f})"))
        st.append((f"Cakupan {h.param['radius_layan_m']:.0f} m", f"{h.persen_cakupan:.1f}%"))
        # dua kolom agar ringkas
        th = tinggi["statistik"]
        atas, bawah = a._atas - 0.006 / th, 0.01 / th
        nb = math.ceil(len(st) / 2)
        dy = (atas - bawah) / nb
        rend = fig.canvas.get_renderer()
        lebar_ax = a.get_window_extent(rend).width
        fs = 6.0 * k
        kolom = [st[:nb], st[nb:]]

        def lebar(t, f):
            tt = a.text(0, 0, t, fontsize=f)
            w = tt.get_window_extent(rend).width / lebar_ax
            tt.remove()
            return w
        # kecilkan font bila label + nilai terpanjang tidak muat di setengah kotak
        while fs > 4.6 * k and any(max(lebar(kk, fs) for kk, _ in c) + max(lebar(f": {vv}", fs) for _, vv in c)
                                   > 0.455 for c in kolom if c):
            fs -= 0.2 * k
        for kol, isi in enumerate(kolom):
            if not isi:
                continue
            x = 0.035 + kol * 0.5
            xv = x + max(lebar(kk, fs) for kk, _ in isi) + 0.012
            for brs, (kk, vv) in enumerate(isi):
                yy = atas - dy * (brs + 0.5)
                a.text(x, yy, kk, fontsize=fs, va="center", color="#333")
                a.text(xv, yy, f": {vv}", fontsize=fs, va="center")

    if tinggi["sumber"]:
        a = P.kotak(tinggi["sumber"], "SUMBER DATA")
        _baris(a, [textwrap.shorten(l, 72) for l in cfg.sumber.strip().splitlines() if l.strip()], k, fs=6)
    if tinggi["catatan"]:
        a = P.kotak(tinggi["catatan"], "CATATAN")
        _baris(a, textwrap.wrap(cfg.catatan, 58), k, fs=6)

    # --- pembuat (+ logo)
    if tinggi["pembuat"]:
        hb = tinggi["pembuat"]
        a = P.kotak(hb)
        tx0, tx1 = _logo_kiri(fig, P, hb, W, H, cfg.logo_pembuat, porsi_lebar=0.26)
        isi = [("Disusun oleh:", 6.6 * k, False), (cfg.pembuat, 8 * k, True)]
        if cfg.instansi:
            isi.append((cfg.instansi, 6.6 * k, False))
        isi.append((f"Tahun {cfg.tahun}", 6.6 * k, False))
        _teks_terpusat(fig, a, [isi], tx0, tx1, isi_tinggi=0.82, sep_pt=2.2)

    keluaran.parent.mkdir(parents=True, exist_ok=True)
    paths = []
    for ext in ("png", "pdf"):
        p = keluaran.with_suffix(f".{ext}")
        fig.savefig(p, dpi=300 if ext == "png" else None)
        paths.append(p)
    plt.close(fig)
    return paths
