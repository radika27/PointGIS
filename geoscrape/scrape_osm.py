"""Scraper OpenStreetMap (Overpass API) — gratis, legal, tanpa API key."""
from __future__ import annotations

import re

import geopandas as gpd
import pandas as pd

from .wilayah import overpass

KATA_UMUM = {"warung", "toko", "kedai", "rumah", "makan", "rm", "depot", "kios", "di", "dan", "&", "the"}
# tag OSM yang jelas bukan objek POI (halte bernama "Halte Bakso ..." dsb.)
BUKAN_POI = {"highway", "public_transport", "railway", "boundary", "place", "landuse"}

KOLOM = ["nama", "kategori", "alamat", "rating", "jml_ulasan", "telepon", "website", "jam_buka",
         "lat", "lon", "sumber", "id_sumber", "url"]


# Frasa yang punya singkatan/sinonim baku: (regex Python untuk filter relevansi,
# regex POSIX untuk Overpass, tag OSM tambahan). Dicocokkan per frasa, bukan per kata,
# agar "sekolah dasar" tidak ikut menjaring SMP/SMA hanya karena kata "sekolah".
SINONIM = {
    "sekolah dasar": (r"sekolah dasar|\bSD\s?N?\b|\bSD\s?(IT|IS|K|Muh|Negeri|Swasta)|\bMI\s?N?\b|madrasah ibtidaiyah",
                      r"sekolah dasar|^SD|[^A-Za-z]SD[ N]|^MI[ N]|madrasah ibtidaiyah",
                      '["isced:level"~"^1"]'),
    "smp": (r"\bSMP\s?N?\b|\bMTs\s?N?\b|sekolah menengah pertama|madrasah tsanawiyah",
            r"^SMP|[^A-Za-z]SMP|^MTs|sekolah menengah pertama|madrasah tsanawiyah", ""),
    "sma": (r"\bSMA\s?N?\b|\bSMK\s?N?\b|\bMA\s?N?\b|sekolah menengah atas|madrasah aliyah",
            r"^SMA|^SMK|[^A-Za-z]SM[AK]|sekolah menengah atas|madrasah aliyah", ""),
    "bakso": (r"bakso|\bbaso\b", r"bakso|baso", ""),
    "puskesmas": (r"puskesmas", r"puskesmas", ""),
    "apotek": (r"apotek|apotik|pharmacy", r"apotek|apotik", '["amenity"="pharmacy"]'),
}


def kata_inti(keyword: str) -> list[str]:
    kata = [k for k in re.split(r"\s+", keyword.lower().strip()) if k and k not in KATA_UMUM]
    return kata or [keyword.lower().strip()]


def pola_kata(keyword: str) -> tuple[str, str, str]:
    """(regex relevansi Python, regex Overpass, filter tag OSM ekstra) untuk kata kunci."""
    kw = keyword.lower().strip()
    for frasa, nilai in SINONIM.items():
        if frasa in kw:
            return nilai
    kata = kata_inti(keyword)
    p = "|".join(re.escape(k) for k in kata)
    return p, p, ""


def scrape_osm(keyword: str, batas: gpd.GeoDataFrame, log=print) -> pd.DataFrame:
    _, pola, tag_ekstra = pola_kata(keyword)
    rel_id = int(batas["osm_id"].iloc[0]) if batas["osm_type"].iloc[0] == "relation" else None
    minx, miny, maxx, maxy = batas.total_bounds
    if rel_id:
        area = f"area(id:{3600000000 + rel_id})->.a;"
        filt = "(area.a)"
    else:
        area = ""
        filt = f"({miny},{minx},{maxy},{maxx})"
    q = (
        f"[out:json][timeout:120];{area}("
        f'nwr["name"~"{pola}",i]{filt};'
        f'nwr["cuisine"~"{pola}",i]{filt};'
        f'nwr["brand"~"{pola}",i]{filt};'
        + (f"nwr{tag_ekstra}{filt};" if tag_ekstra else "")
        + ");out center tags;"
    )
    log(f"OSM: query Overpass pola /{pola}/ ...")
    data = overpass(q)
    rows = []
    for el in data.get("elements", []):
        t = el.get("tags", {})
        if BUKAN_POI & set(t):
            continue
        lat = el.get("lat", el.get("center", {}).get("lat"))
        lon = el.get("lon", el.get("center", {}).get("lon"))
        if lat is None:
            continue
        alamat = ", ".join(x for x in [t.get("addr:street"), t.get("addr:housenumber"),
                                        t.get("addr:subdistrict"), t.get("addr:city")] if x)
        rows.append({
            "nama": t.get("name", "(tanpa nama)"),
            "kategori": t.get("amenity") or t.get("shop") or t.get("cuisine") or "",
            "alamat": alamat,
            "rating": None, "jml_ulasan": None,
            "telepon": t.get("phone") or t.get("contact:phone"),
            "website": t.get("website"),
            "jam_buka": t.get("opening_hours"),
            "lat": lat, "lon": lon,
            "sumber": "OpenStreetMap",
            "id_sumber": f"{el['type']}/{el['id']}",
            "url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
        })
    log(f"OSM: {len(rows)} fitur ditemukan")
    return pd.DataFrame(rows, columns=KOLOM)
