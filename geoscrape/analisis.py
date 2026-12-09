"""Analisis spasial wilayah untuk titik lokasi (POI) hasil scraping.

Semua pengukuran dilakukan di CRS UTM lokal (meter), bukan derajat.
Metode:
  - Kepadatan per unit analisis (kecamatan OSM bila ada, jika tidak grid heksagon)
  - Nearest Neighbour Index (Clark & Evans, 1954)
  - Global Moran's I (uji permutasi) pada jumlah per unit
  - Getis-Ord Gi* (hotspot/coldspot) pada jumlah per unit
  - Kernel Density Estimation (Gaussian) di grid raster
  - Pusat rata-rata (mean center) + Standard Deviational Ellipse (1 SD)
  - Jangkauan layanan (buffer r meter) dan area kurang terlayani
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.affinity import rotate, scale
from shapely.geometry import Point, Polygon

from .wilayah import utm_crs


# ---------------------------------------------------------------- pembersihan
def ke_titik(df: pd.DataFrame) -> gpd.GeoDataFrame:
    df = df.dropna(subset=["lat", "lon"]).copy()
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326")


def bersihkan(df: pd.DataFrame, batas: gpd.GeoDataFrame, kata: str | list[str] | None = None,
              hanya_relevan: bool = True, dedup_m: float = 25.0) -> tuple[gpd.GeoDataFrame, dict]:
    """Klip ke wilayah, saring relevansi, hapus duplikat. Mengembalikan (gdf, laporan)."""
    lap = {"mentah": len(df)}
    g = ke_titik(df)
    g = g.drop_duplicates(subset=["id_sumber"])
    lap["unik_id"] = len(g)
    # predicate 'covers' (wilayah menutupi titik) -> titik tepat di garis batas ikut terhitung
    g = g[batas.geometry.iloc[0].covers(g.geometry.values)] if len(g) else g
    lap["dalam_wilayah"] = len(g)
    if hanya_relevan and kata and len(g):
        from .scrape_osm import pola_kata
        teks_kw = kata if isinstance(kata, str) else " ".join(kata)
        pola = re.compile(pola_kata(teks_kw)[0], re.I)
        teks = g["nama"].fillna("") + " " + g["kategori"].fillna("")
        g = g[teks.str.contains(pola)]
    lap["relevan"] = len(g)
    if len(g) > 1 and dedup_m > 0:  # nama sama & berjarak < dedup_m = entri ganda (OSM vs Google)
        utm = utm_crs(*batas.geometry.iloc[0].centroid.coords[0])
        gu = g.to_crs(utm).reset_index(drop=True)
        kunci = gu["nama"].str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
        buang = set()
        xy = np.c_[gu.geometry.x, gu.geometry.y]
        for i in range(len(gu)):
            if i in buang:
                continue
            d = np.hypot(*(xy[i + 1:] - xy[i]).T)
            for j in np.nonzero(d < dedup_m)[0] + i + 1:
                if kunci[j] == kunci[i]:
                    buang.add(j)
        g = g.iloc[[i for i in range(len(g)) if i not in buang]]
    lap["final"] = len(g)
    g = g.reset_index(drop=True)
    g.insert(0, "fid", np.arange(1, len(g) + 1))
    return g, lap


# ---------------------------------------------------------------- unit analisis
def grid_heksagon(batas_utm: gpd.GeoDataFrame, ukuran_m: float) -> gpd.GeoDataFrame:
    """Grid heksagon (flat-top), ukuran_m = jarak antar-sisi berhadapan."""
    geom = batas_utm.geometry.iloc[0]
    r = ukuran_m / math.sqrt(3)  # jari-jari sudut
    w, h = 2 * r, ukuran_m
    minx, miny, maxx, maxy = geom.bounds
    sel = []
    col = 0
    x = minx - w
    while x < maxx + w:
        y0 = miny - h + (h / 2 if col % 2 else 0)
        y = y0
        while y < maxy + h:
            hx = Polygon([(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a)))
                          for a in range(0, 360, 60)])
            if hx.intersects(geom):
                sel.append(hx.intersection(geom))
            y += h
        x += 1.5 * r
        col += 1
    g = gpd.GeoDataFrame({"nama": [f"H{i + 1:03d}" for i in range(len(sel))]}, geometry=sel, crs=batas_utm.crs)
    return g[g.area > 0.05 * (3 * math.sqrt(3) / 2 * r * r)].reset_index(drop=True)


def _tetangga(unit: gpd.GeoDataFrame) -> list[np.ndarray]:
    """Ketetanggaan contiguity (sisi/sudut bersentuhan, toleransi 1 m)."""
    buf = unit.copy()
    buf["geometry"] = unit.geometry.buffer(1.0)
    j = gpd.sjoin(buf[["geometry"]], unit[["geometry"]], predicate="intersects", how="left")
    tet = [np.array([], dtype=int)] * len(unit)
    for i, grp in j.groupby(level=0):
        tet[i] = np.array([k for k in grp["index_right"].dropna().astype(int) if k != i])
    return tet


def morans_i(x: np.ndarray, tet: list[np.ndarray], perm: int = 499, seed: int = 42) -> dict:
    n = len(x)
    if n < 4 or np.allclose(x, x.mean()):
        return {"I": float("nan"), "EI": float("nan"), "p": float("nan"), "z": float("nan")}

    def hitung(v):
        z = v - v.mean()
        num = sum(z[i] * z[t].mean() for i, t in enumerate(tet) if len(t))  # W baris-standar
        s0 = sum(1 for t in tet if len(t))
        return (n / s0) * num / (z @ z)

    I = hitung(x)
    rng = np.random.default_rng(seed)
    sim = np.array([hitung(rng.permutation(x)) for _ in range(perm)])
    lebih = (np.sum(sim >= I) if I >= sim.mean() else np.sum(sim <= I))
    return {"I": float(I), "EI": -1 / (n - 1), "z": float((I - sim.mean()) / (sim.std() or 1)),
            "p": float((lebih + 1) / (perm + 1))}


def getis_ord_gi_star(x: np.ndarray, tet: list[np.ndarray]) -> np.ndarray:
    n = len(x)
    xb, s = x.mean(), math.sqrt((x ** 2).mean() - x.mean() ** 2)
    out = np.zeros(n)
    if s == 0:
        return out
    for i, t in enumerate(tet):
        idx = np.append(t, i)  # Gi* menyertakan diri sendiri
        wsum = len(idx)
        num = x[idx].sum() - xb * wsum
        den = s * math.sqrt((n * wsum - wsum ** 2) / (n - 1))
        out[i] = num / den if den else 0
    return out


def kelas_gi(z: float) -> str:
    a = abs(z)
    lvl = "99%" if a >= 2.576 else "95%" if a >= 1.96 else "90%" if a >= 1.645 else None
    if not lvl:
        return "Tidak signifikan"
    return f"{'Hotspot' if z > 0 else 'Coldspot'} {lvl}"


# ---------------------------------------------------------------- statistik titik
def nni(xy: np.ndarray, luas_m2: float) -> dict:
    n = len(xy)
    if n < 3:
        return {"n": n}
    d = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1))
    np.fill_diagonal(d, np.inf)
    dmin = d.min(1)
    obs = dmin.mean()
    exp = 0.5 / math.sqrt(n / luas_m2)
    se = 0.26136 / math.sqrt(n * n / luas_m2)
    z = (obs - exp) / se
    R = obs / exp
    pola = "Mengelompok (clustered)" if z < -1.96 else "Menyebar (dispersed)" if z > 1.96 else "Acak (random)"
    return {"n": n, "jarak_obs_m": obs, "jarak_harapan_m": exp, "R": R, "z": z, "pola": pola,
            "jarak_tetangga_m": dmin}


def elips_sd(xy: np.ndarray) -> tuple[Point, Polygon | None, dict]:
    c = xy.mean(0)
    if len(xy) < 3:
        return Point(c), None, {}
    dx, dy = (xy - c).T
    a = (dx ** 2).sum() - (dy ** 2).sum()
    b = math.sqrt(a ** 2 + 4 * (dx * dy).sum() ** 2)
    theta = math.atan((a + b) / (2 * (dx * dy).sum())) if (dx * dy).sum() else 0.0
    ct, st = math.cos(theta), math.sin(theta)
    sx = math.sqrt(2 * ((dx * ct - dy * st) ** 2).sum() / len(xy))
    sy = math.sqrt(2 * ((dx * st + dy * ct) ** 2).sum() / len(xy))
    e = scale(Point(c).buffer(1, quad_segs=32), sx, sy)
    e = rotate(e, -math.degrees(theta), origin=Point(c))
    # azimut sumbu panjang dari utara (searah jarum jam), lewat vektor eigen kovarians
    val, vec = np.linalg.eigh(np.cov(np.c_[dx, dy].T))
    vx, vy = vec[:, int(np.argmax(val))]
    azimut = math.degrees(math.atan2(vx, vy)) % 180
    return Point(c), e, {"sumbu_x_m": sx, "sumbu_y_m": sy, "sumbu_panjang_m": max(sx, sy),
                         "sumbu_pendek_m": min(sx, sy), "rotasi_deg": azimut}


def kde_grid(xy: np.ndarray, geom, sel_m: float = 100, bandwidth_m: float | None = None):
    """Gaussian KDE -> (array kepadatan per km², transform affine (x0, y0, sel), bandwidth)."""
    n = len(xy)
    if bandwidth_m is None:  # aturan Silverman 2D, dibatasi agar tetap lokal
        sd = math.sqrt(0.5 * (xy[:, 0].var() + xy[:, 1].var())) if n > 1 else 500
        bandwidth_m = float(np.clip(1.06 * sd * n ** (-1 / 5), 150, 1500))
    minx, miny, maxx, maxy = geom.bounds
    xs = np.arange(minx, maxx, sel_m) + sel_m / 2
    ys = np.arange(maxy, miny, -sel_m) - sel_m / 2
    gx, gy = np.meshgrid(xs, ys)
    dens = np.zeros_like(gx)
    for x, y in xy:
        dens += np.exp(-((gx - x) ** 2 + (gy - y) ** 2) / (2 * bandwidth_m ** 2))
    dens *= 1e6 / (2 * math.pi * bandwidth_m ** 2)  # titik per km²
    from shapely import contains_xy
    mask = contains_xy(geom, gx, gy)
    dens[~mask] = np.nan
    return dens, (minx, maxy, sel_m), bandwidth_m


# ---------------------------------------------------------------- orkestrasi
@dataclass
class HasilAnalisis:
    crs_utm: str
    luas_km2: float
    n: int
    titik: gpd.GeoDataFrame
    unit: gpd.GeoDataFrame
    jenis_unit: str
    nni: dict
    moran: dict
    pusat: gpd.GeoDataFrame
    elips: gpd.GeoDataFrame | None
    elips_info: dict
    cakupan: gpd.GeoDataFrame
    persen_cakupan: float
    kurang_layan: gpd.GeoDataFrame
    kde: tuple
    param: dict = field(default_factory=dict)
    ringkasan: list[str] = field(default_factory=list)


def analisis(titik: gpd.GeoDataFrame, batas: gpd.GeoDataFrame, sub: gpd.GeoDataFrame | None = None,
             hex_m: float = 1000, radius_layan_m: float = 500, ambang_jauh_m: float = 1000,
             keyword: str = "") -> HasilAnalisis:
    utm = utm_crs(*batas.geometry.iloc[0].centroid.coords[0])
    bu = batas.to_crs(utm)
    geom = bu.geometry.iloc[0]
    luas = geom.area
    tu = titik.to_crs(utm)
    xy = np.c_[tu.geometry.x, tu.geometry.y] if len(tu) else np.zeros((0, 2))

    # unit analisis
    if sub is not None and len(sub) >= 3:
        unit = sub.to_crs(utm)[["nama", "geometry"]].reset_index(drop=True)
        jenis = "Batas administrasi"
    else:
        unit = grid_heksagon(bu, hex_m)
        jenis = f"Grid heksagon {hex_m:.0f} m"
    # titik -> unit: within, one-to-one diharapkan (unit tidak tumpang tindih)
    j = gpd.sjoin(tu[["fid", "geometry"]], unit[["geometry"]], predicate="within", how="left")
    j = j[~j.index.duplicated()]
    hit = j["index_right"].value_counts()
    unit["jumlah"] = unit.index.map(hit).fillna(0).astype(int)
    unit["luas_km2"] = unit.area / 1e6
    unit["kepadatan_km2"] = unit["jumlah"] / unit["luas_km2"]
    if "rating" in tu and tu["rating"].notna().any():
        tu2 = tu.assign(_u=j["index_right"])
        unit["rating_rata2"] = unit.index.map(tu2.groupby("_u")["rating"].mean()).astype(float).round(2)
    tet = _tetangga(unit)
    x = unit["jumlah"].to_numpy(float)
    unit["gi_z"] = getis_ord_gi_star(x, tet).round(3)
    unit["gi_kelas"] = unit["gi_z"].map(kelas_gi)
    titik = titik.assign(unit=j["index_right"].map(unit["nama"]).values)

    nn = nni(xy, luas)
    if "jarak_tetangga_m" in nn:
        titik = titik.assign(jarak_tetangga_m=np.round(nn["jarak_tetangga_m"], 1))
    mo = morans_i(x, tet)

    c, e, einfo = elips_sd(xy) if len(xy) else (geom.centroid, None, {})
    pusat = gpd.GeoDataFrame({"nama": ["Pusat rata-rata"]}, geometry=[c], crs=utm)
    elips = gpd.GeoDataFrame({"nama": ["Elips deviasi standar (1 SD)"]}, geometry=[e], crs=utm) if e else None

    if len(tu):
        layan = tu.geometry.buffer(radius_layan_m).union_all().intersection(geom)
    else:
        layan = Polygon()
    cakupan = gpd.GeoDataFrame({"nama": [f"Jangkauan {radius_layan_m:.0f} m"]}, geometry=[layan], crs=utm)
    persen = 100 * layan.area / luas

    # area kurang terlayani: grid 250 m yang pusatnya > ambang dari titik terdekat
    g250 = grid_heksagon(bu, 250)
    if len(tu):
        cen = g250.geometry.centroid
        dmin = np.sqrt(((np.c_[cen.x, cen.y][:, None, :] - xy[None]) ** 2).sum(-1)).min(1)
    else:
        dmin = np.full(len(g250), np.inf)
    g250["jarak_terdekat_m"] = np.round(dmin, 0)
    kurang = g250[g250["jarak_terdekat_m"] > ambang_jauh_m]
    if len(kurang):
        kurang = gpd.GeoDataFrame({"nama": ["Kurang terlayani"],
                                   "luas_km2": [kurang.union_all().area / 1e6]},
                                  geometry=[kurang.union_all()], crs=utm)
    else:
        kurang = gpd.GeoDataFrame({"nama": [], "luas_km2": []}, geometry=[], crs=utm)

    kde = kde_grid(xy, geom) if len(xy) >= 2 else (None, None, None)

    h = HasilAnalisis(utm, luas / 1e6, len(titik), titik, unit, jenis, nn, mo, pusat, elips, einfo,
                      cakupan, persen, kurang, kde,
                      param={"hex_m": hex_m, "radius_layan_m": radius_layan_m, "ambang_jauh_m": ambang_jauh_m,
                             "keyword": keyword, "jenis": jenis_objek(keyword)})
    h.ringkasan = narasi(h)
    return h


FASILITAS_PUBLIK = ("sekolah", "sd", "smp", "sma", "smk", "madrasah", "puskesmas", "rumah sakit", "klinik",
                    "posyandu", "masjid", "gereja", "pura", "vihara", "kantor", "polsek", "taman", "perpustakaan",
                    "halte", "spbu", "pasar", "apotek", "bank", "atm")


USAHA_KOMERSIAL = ("warung", "toko", "kafe", "cafe", "kedai", "restoran", "rumah makan", "bakso", "mie", "kopi",
                   "laundry", "bengkel", "hotel", "penginapan", "minimarket", "indomaret", "alfamart", "salon",
                   "barbershop", "butik", "distro", "konter", "cuci", "katering", "angkringan", "usaha", "umkm")

# frasa interpretasi per jenis objek; "umum" dipakai bila kata kunci bukan fasilitas maupun usaha
FRASA = {
    "fasilitas": {
        "kumpul": "fasilitas terkonsentrasi di kawasan permukiman padat dan pusat kota, sehingga ada bagian wilayah "
                  "yang aksesnya lebih jauh — perlu dicek terhadap sebaran penduduk usia layanan.",
        "hot": "Ini kawasan konsentrasi layanan; penambahan fasilitas baru di sini kurang efisien.",
        "cold": "kandidat prioritas pemerataan/penambahan fasilitas bila jumlah penduduk di sana memadai.",
        "gap": "prioritas evaluasi aksesibilitas/zonasi layanan."},
    "usaha": {
        "kumpul": "tempat usaha cenderung berkumpul di koridor/simpul tertentu (jalan arteri, pasar, kampus, "
                  "kawasan wisata) — indikasi persaingan lokal yang ketat.",
        "hot": "Ini zona pasar jenuh — cocok untuk benchmarking, bukan prioritas lokasi baru.",
        "cold": "kandidat peluang pasar bila permintaan (penduduk, sekolah, perkantoran) di sana memadai.",
        "gap": "tandai sebagai celah pasar."},
    "umum": {
        "kumpul": "titik cenderung berkumpul di koridor/simpul tertentu (jalan utama, pusat kegiatan, kawasan "
                  "padat) dan tidak tersebar merata di seluruh wilayah.",
        "hot": "Ini kawasan konsentrasi titik tertinggi di wilayah kajian.",
        "cold": "kawasan dengan titik jauh lebih sedikit dari rata-rata; periksa apakah karena faktor fisik "
                "(lahan kosong, sawah, hutan) atau memang belum terlayani.",
        "gap": "tandai sebagai celah sebaran untuk ditinjau lebih lanjut."},
}


def jenis_objek(keyword: str) -> str:
    kw = f" {(keyword or '').lower()} "
    if any(k in kw for k in FASILITAS_PUBLIK):
        return "fasilitas"
    if any(k in kw for k in USAHA_KOMERSIAL):
        return "usaha"
    return "umum"


def narasi(h: HasilAnalisis) -> list[str]:
    """Interpretasi otomatis gaya laporan analisis wilayah (istilah menyesuaikan jenis objek)."""
    jenis = h.param.get("jenis") if h.param.get("jenis") in FRASA else "umum"
    fas, F = jenis == "fasilitas", FRASA[jenis]
    obj = h.param.get("keyword") or "titik lokasi"
    t = []
    t.append(f"Ditemukan {h.n} titik {obj} di wilayah seluas {h.luas_km2:.2f} km² "
             f"(kepadatan rata-rata {h.n / h.luas_km2:.2f} titik/km²). Pengukuran memakai CRS {h.crs_utm}.")
    if "R" in h.nni:
        t.append(f"Nearest Neighbour Index R = {h.nni['R']:.3f} (z = {h.nni['z']:.2f}) → pola sebaran "
                 f"{h.nni['pola'].lower()}. Jarak rata-rata ke {obj} terdekat {h.nni['jarak_obs_m']:.0f} m, "
                 f"sedangkan pada sebaran acak diharapkan {h.nni['jarak_harapan_m']:.0f} m.")
        if h.nni["R"] < 1:
            t.append("R < 1 menunjukkan pemusatan: " + F["kumpul"])
        elif h.nni["R"] > 1.2 and fas:
            t.append("R > 1 menunjukkan sebaran cenderung merata — pola yang ideal untuk fasilitas pelayanan publik.")
    if not math.isnan(h.moran.get("I", float("nan"))):
        sig = h.moran["p"] < 0.05
        t.append(f"Moran's I = {h.moran['I']:.3f} (p = {h.moran['p']:.3f}, unit: {h.jenis_unit}) → "
                 + ("autokorelasi spasial positif yang signifikan: unit padat bertetangga dengan unit padat."
                    if sig and h.moran["I"] > 0 else
                    "pola papan catur (unit padat dikelilingi unit jarang)." if sig else
                    "tidak ada autokorelasi spasial yang signifikan antarunit."))
    u = h.unit
    hot = u[u["gi_kelas"].str.startswith("Hotspot")]
    cold = u[u["gi_kelas"].str.startswith("Coldspot")]
    if len(hot):
        top = u.sort_values("gi_z", ascending=False).head(3)["nama"].tolist()
        t.append(f"Getis-Ord Gi*: {len(hot)} unit hotspot signifikan (terkuat: {', '.join(top)}). " + F["hot"])
    if len(cold):
        t.append(f"Terdapat {len(cold)} unit coldspot signifikan — " + F["cold"])
    t.append(f"Jangkauan layanan {h.param['radius_layan_m']:.0f} m (±6–7 menit jalan kaki) menutupi "
             f"{h.persen_cakupan:.1f}% luas wilayah.")
    if len(h.kurang_layan):
        t.append(f"Area kurang terlayani (> {h.param['ambang_jauh_m']:.0f} m dari {obj} terdekat) seluas "
                 f"{h.kurang_layan['luas_km2'].iloc[0]:.2f} km² — " + F["gap"])
    if h.elips_info:
        az = h.elips_info["rotasi_deg"]
        arah = ("utara–selatan" if az < 22.5 or az >= 157.5 else "timur laut–barat daya" if az < 67.5
                else "timur–barat" if az < 112.5 else "barat laut–tenggara")
        t.append(f"Elips deviasi standar: sumbu panjang {h.elips_info['sumbu_panjang_m']:.0f} m, sumbu pendek "
                 f"{h.elips_info['sumbu_pendek_m']:.0f} m, azimut ±{az:.0f}° → sebaran memanjang arah {arah}.")
    t.append("Catatan: data scraping hanya merekam objek yang terdaftar daring (bias keterwakilan); hasil analisis "
             "grid bergantung pada ukuran sel (MAUP).")
    return t
