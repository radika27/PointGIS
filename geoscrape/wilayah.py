"""Batas wilayah: geocoding Nominatim + sub-wilayah administratif dari OSM.

Semua geometri disimpan dalam EPSG:4326; pengukuran (luas, jarak) selalu
dilakukan setelah to_crs() ke zona UTM lokal (lihat utm_crs()).
"""
from __future__ import annotations

import math
import time

import geopandas as gpd
import requests
from shapely.geometry import LineString, shape
from shapely.ops import polygonize, unary_union

UA = {"User-Agent": "GeoScrapeWilayah/1.0 (analisis wilayah; non-komersial)"}
NOMINATIM = "https://nominatim.openstreetmap.org"
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]


def overpass(query: str, timeout: int = 180, ulang: int = 2) -> dict:
    """Jalankan query Overpass dengan fallback antar-mirror."""
    last = None
    for attempt in range(ulang):
        for ep in OVERPASS_MIRRORS:
            try:
                r = requests.post(ep, data={"data": query}, headers=UA, timeout=timeout)
                if r.ok and "json" in r.headers.get("content-type", ""):
                    return r.json()
                last = f"{ep}: HTTP {r.status_code}"
            except requests.RequestException as e:  # pragma: no cover - jaringan
                last = f"{ep}: {e}"
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Semua server Overpass gagal ({last})")


def utm_crs(lon: float, lat: float) -> str:
    """Zona UTM WGS84 untuk titik pusat (Surakarta -> EPSG:32749)."""
    zone = int(math.floor((lon + 180) / 6) + 1)
    return f"EPSG:{(32700 if lat < 0 else 32600) + zone}"


def cari_wilayah(nama: str) -> gpd.GeoDataFrame:
    """Geocode nama wilayah -> GeoDataFrame 1 baris berisi poligon batas."""
    params = {"q": nama, "format": "jsonv2", "polygon_geojson": 1, "limit": 5}
    r = requests.get(f"{NOMINATIM}/search", params=params, headers=UA, timeout=60)
    r.raise_for_status()
    hasil = [h for h in r.json() if h.get("geojson", {}).get("type") in ("Polygon", "MultiPolygon")]
    if not hasil:
        raise ValueError(f"Wilayah '{nama}' tidak ditemukan sebagai poligon di OSM/Nominatim")
    h = hasil[0]
    gdf = gpd.GeoDataFrame(
        [{
            "nama": h.get("name") or nama,
            "nama_lengkap": h["display_name"],
            "osm_type": h["osm_type"],
            "osm_id": int(h["osm_id"]),
            "tipe": h.get("addresstype", ""),
        }],
        geometry=[shape(h["geojson"])],
        crs="EPSG:4326",
    )
    gdf["geometry"] = gdf.geometry.make_valid()
    return gdf


def _relasi_ke_poligon(rel: dict):
    garis = [
        LineString([(p["lon"], p["lat"]) for p in m["geometry"]])
        for m in rel.get("members", [])
        if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("geometry")
    ]
    polys = list(polygonize(unary_union(garis))) if garis else []
    return unary_union(polys) if polys else None


def sub_wilayah(batas: gpd.GeoDataFrame, level: str = "6|7|8") -> gpd.GeoDataFrame | None:
    """Coba ambil batas administrasi di bawahnya (kecamatan/kelurahan) dari OSM.

    Mengembalikan None bila OSM tidak punya data yang menutupi >=60% wilayah
    (kasus umum di Indonesia, mis. kecamatan Surakarta).
    """
    minx, miny, maxx, maxy = batas.total_bounds
    # tahap 1 (ringan): daftar relasi + bbox saja
    q1 = (
        f'[out:json][timeout:40];rel["boundary"="administrative"]["admin_level"~"^({level})$"]'
        f"({miny},{minx},{maxy},{maxx});out tags bb;"
    )
    try:
        daftar = overpass(q1, timeout=50, ulang=1)
    except RuntimeError:
        return None
    tol = 0.01  # ~1 km
    ids = [el["id"] for el in daftar.get("elements", [])
           if "bounds" in el
           and el["bounds"]["minlon"] >= minx - tol and el["bounds"]["maxlon"] <= maxx + tol
           and el["bounds"]["minlat"] >= miny - tol and el["bounds"]["maxlat"] <= maxy + tol]
    if len(ids) < 3:
        return None
    # tahap 2: geometri hanya untuk relasi yang berada di dalam wilayah
    q2 = f"[out:json][timeout:90];rel(id:{','.join(map(str, ids))});out geom;"
    try:
        data = overpass(q2, timeout=100, ulang=1)
    except RuntimeError:
        return None
    induk = batas.geometry.iloc[0]
    utm = utm_crs(*induk.centroid.coords[0])
    baris = []
    for el in data.get("elements", []):
        geom = _relasi_ke_poligon(el)
        if geom is None or geom.is_empty:
            continue
        inter = geom.intersection(induk)
        if inter.is_empty or inter.area < 0.6 * geom.area:  # harus mayoritas di dalam wilayah
            continue
        t = el.get("tags", {})
        baris.append({"nama": t.get("name", f"rel {el['id']}"), "admin_level": t.get("admin_level"), "geometry": inter})
    if not baris:
        return None
    gdf = gpd.GeoDataFrame(baris, crs="EPSG:4326")
    # pilih level yang paling menutupi wilayah
    luas_induk = batas.to_crs(utm).area.iloc[0]
    terbaik = None
    for lvl, grp in gdf.groupby("admin_level"):
        cakupan = grp.to_crs(utm).union_all().area / luas_induk
        if cakupan >= 0.6 and (terbaik is None or cakupan > terbaik[1]):
            terbaik = (grp.reset_index(drop=True), cakupan)
    return terbaik[0] if terbaik else None
