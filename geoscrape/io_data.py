"""Impor (Add Data) dan ekspor layer: KML, DXF, SHP, GeoJSON, GPKG, CSV, XLSX."""
from __future__ import annotations

import io
import shutil
import tempfile
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

FORMAT_IMPOR = {".geojson", ".json", ".kml", ".dxf", ".shp", ".zip", ".gpkg", ".csv", ".xlsx"}
MAKS_BYTE = 200 * 1024 * 1024
EKS_SHP = {".shp", ".shx", ".dbf", ".prj", ".cpg", ".qix", ".sbn", ".sbx"}

KOLOM_LAT = ("lat", "latitude", "lintang", "y")
KOLOM_LON = ("lon", "lng", "long", "longitude", "bujur", "x")


def _cari_kolom(cols, kandidat):
    low = {c.lower().strip(): c for c in cols}
    return next((low[k] for k in kandidat if k in low), None)


def _dari_tabel(df: pd.DataFrame) -> gpd.GeoDataFrame:
    la, lo = _cari_kolom(df.columns, KOLOM_LAT), _cari_kolom(df.columns, KOLOM_LON)
    if not la or not lo:
        raise ValueError("Tabel harus punya kolom lat/lon (latitude/longitude, lintang/bujur)")
    df = df.dropna(subset=[la, lo])
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lo].astype(float), df[la].astype(float)),
                            crs="EPSG:4326")


EKS_VEKTOR = {".shp", ".kml", ".geojson", ".json", ".dxf", ".gpkg"}


def _ekstrak_zip(data: bytes, tujuan: Path) -> list[Path]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        total = 0
        for info in z.infolist():
            nama = Path(info.filename)
            if info.is_dir() or nama.suffix.lower() not in EKS_SHP | EKS_VEKTOR:
                continue
            if nama.is_absolute() or ".." in nama.parts:
                raise ValueError("Isi ZIP tidak aman (path traversal)")
            total += info.file_size
            if total > MAKS_BYTE:
                raise ValueError("Isi ZIP terlalu besar")
            with z.open(info) as src, open(tujuan / nama.name, "wb") as dst:  # diratakan, tanpa subfolder
                shutil.copyfileobj(src, dst)
    utama = sorted(f for f in tujuan.iterdir() if f.suffix.lower() in EKS_VEKTOR)
    if not utama:
        raise ValueError("ZIP tidak berisi file vektor (.shp/.kml/.geojson/.dxf/.gpkg)")
    return utama


def baca_layer(nama_file: str, data: bytes, crs_bila_kosong: str | None = None,
               file_pendamping: dict[str, bytes] | None = None) -> list[tuple[str, gpd.GeoDataFrame]]:
    """Baca file unggahan -> daftar (nama_layer, GeoDataFrame EPSG:4326).

    crs_bila_kosong: dipakai HANYA jika file tidak punya CRS (mis. DXF/SHP tanpa .prj);
    tidak pernah menebak CRS dari rentang koordinat.
    """
    ext = Path(nama_file).suffix.lower()
    if ext not in FORMAT_IMPOR:
        raise ValueError(f"Format {ext} belum didukung")
    if len(data) > MAKS_BYTE:
        raise ValueError("File terlalu besar (maks 200 MB)")
    stem = Path(nama_file).stem
    if ext == ".csv":
        return [(stem, _dari_tabel(pd.read_csv(io.BytesIO(data))))]
    if ext == ".xlsx":
        return [(stem, _dari_tabel(pd.read_excel(io.BytesIO(data))))]

    tmp = Path(tempfile.mkdtemp(prefix="geoscrape_"))
    try:
        if ext == ".zip":
            paths = _ekstrak_zip(data, tmp)
        else:
            path = tmp / f"{stem}{ext}"
            path.write_bytes(data)
            for n, b in (file_pendamping or {}).items():  # .shx/.dbf/.prj yang diunggah bersamaan
                if Path(n).suffix.lower() in EKS_SHP:
                    (tmp / f"{stem}{Path(n).suffix.lower()}").write_bytes(b)
            paths = [path]
        import pyogrio
        sumber = [(pth, l[0]) for pth in paths for l in pyogrio.list_layers(pth)]
        out = []
        for path, lyr in sumber:
            g = gpd.read_file(path, layer=lyr, engine="pyogrio")
            if g.empty or g.geometry.isna().all():
                continue
            if g.crs is None:
                if not crs_bila_kosong:
                    raise ValueError(f"Layer '{lyr}' tidak memiliki CRS. Pilih CRS sumber (mis. EPSG:32749 "
                                     "untuk DXF dalam UTM 49S) lalu unggah ulang.")
                g = g.set_crs(crs_bila_kosong)
            g = g[g.geometry.notna() & ~g.geometry.is_empty]
            g["geometry"] = g.geometry.make_valid()
            g = g.to_crs(4326)
            # kolom non-skalar (list/dict dari KML) -> teks agar aman untuk tabel/ekspor
            for c in g.columns:
                if c != "geometry" and g[c].dtype == object:
                    g[c] = g[c].map(lambda v: v if v is None or isinstance(v, (str, int, float)) else str(v))
            label = stem if len(sumber) == 1 else (path.stem if path.stem == lyr else f"{path.stem}:{lyr}")
            out.append((label, g.reset_index(drop=True)))
        if not out:
            raise ValueError("Tidak ada fitur bergeometri di file ini")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ ekspor
def _bersih_atribut(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    g = g.copy()
    for c in g.columns:
        if c != "geometry" and g[c].dtype == object:
            g[c] = g[c].astype("string")
    return g


def _nama_shp(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    peta = {}
    dipakai = set()
    for c in g.columns:
        if c == "geometry":
            continue
        n = c[:10]
        k = 1
        while n.lower() in dipakai:
            n = f"{c[:8]}{k:02d}"
            k += 1
        dipakai.add(n.lower())
        peta[c] = n
    return g.rename(columns=peta)


def ekspor(layers: dict[str, gpd.GeoDataFrame], fmt: str, folder: Path, nama_dasar: str,
           crs_utm: str | None = None, ringkasan: list[str] | None = None) -> Path:
    """Tulis layer ke format pilihan. Mengembalikan path file (zip bila multi-file)."""
    folder.mkdir(parents=True, exist_ok=True)
    layers = {k: v for k, v in layers.items() if v is not None and len(v)}
    fmt = fmt.lower()
    if fmt == "csv":
        p = folder / f"{nama_dasar}.csv"
        t = layers["titik_lokasi"].to_crs(4326)
        pd.DataFrame(t.drop(columns="geometry")).to_csv(p, index=False, encoding="utf-8-sig")
        return p
    if fmt == "xlsx":
        p = folder / f"{nama_dasar}.xlsx"
        with pd.ExcelWriter(p) as xw:
            for k, g in layers.items():
                df = pd.DataFrame(g.drop(columns="geometry"))
                if k == "titik_lokasi":
                    df = df.copy()
                df.to_excel(xw, sheet_name=k[:31], index=False)
            if ringkasan:
                pd.DataFrame({"interpretasi": ringkasan}).to_excel(xw, sheet_name="interpretasi", index=False)
        return p
    if fmt == "gpkg":
        p = folder / f"{nama_dasar}.gpkg"
        p.unlink(missing_ok=True)
        for k, g in layers.items():
            _bersih_atribut(g.to_crs(4326)).to_file(p, layer=k, driver="GPKG", engine="pyogrio")
        return p
    if fmt in ("geojson", "kml", "shp", "dxf"):
        sub = folder / f"{nama_dasar}_{fmt}"
        shutil.rmtree(sub, ignore_errors=True)
        sub.mkdir(parents=True)
        for k, g in layers.items():
            if fmt == "geojson":
                _bersih_atribut(g.to_crs(4326)).to_file(sub / f"{k}.geojson", driver="GeoJSON", engine="pyogrio")
            elif fmt == "kml":
                gg = _bersih_atribut(g.to_crs(4326))
                if "nama" in gg:
                    gg = gg.rename(columns={"nama": "Name"})
                gg.to_file(sub / f"{k}.kml", driver="KML", engine="pyogrio")
            elif fmt == "shp":
                gg = _nama_shp(_bersih_atribut(g.to_crs(4326)))
                gg.to_file(sub / f"{k}.shp", driver="ESRI Shapefile", engine="pyogrio", encoding="UTF-8")
            elif fmt == "dxf":
                # CAD bekerja dalam meter -> tulis dalam UTM; atribut DXF hanya 'Layer'
                gg = g.to_crs(crs_utm or g.estimate_utm_crs())
                gpd.GeoDataFrame({"Layer": [k] * len(gg)}, geometry=gg.geometry.values, crs=gg.crs) \
                    .to_file(sub / f"{k}.dxf", driver="DXF", engine="pyogrio")
                (sub / "BACA_CRS.txt").write_text(f"Koordinat DXF dalam {gg.crs.to_string()} (meter).\n",
                                                  encoding="utf-8")
        p = folder / f"{nama_dasar}_{fmt}.zip"
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sub.iterdir():
                z.write(f, f.name)
        shutil.rmtree(sub, ignore_errors=True)
        return p
    raise ValueError(f"Format ekspor {fmt} tidak dikenal")
