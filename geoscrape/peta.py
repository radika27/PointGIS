"""Peta web interaktif (folium/Leaflet) dengan semua layer analisis."""
from __future__ import annotations

import html
import math

import folium
import geopandas as gpd
import numpy as np
from folium import plugins

from .analisis import HasilAnalisis
from .layout import WARNA_GI

PALET = ["#ffffb2", "#fecc5c", "#fd8d3c", "#f03b20", "#bd0026"]
WARNA_TAMBAHAN = ["#7b3294", "#008837", "#e66101", "#0571b0", "#ca0020", "#525252"]


def _popup(row, kolom):
    baris = []
    for k in kolom:
        v = row.get(k)
        if v is None or (isinstance(v, float) and math.isnan(v)) or v == "":
            continue
        if k == "url":
            v = f'<a href="{html.escape(str(v))}" target="_blank" rel="noopener">buka sumber</a>'
        else:
            v = html.escape(str(v))
        baris.append(f"<tr><th style='text-align:left;padding-right:6px'>{k}</th><td>{v}</td></tr>")
    return folium.Popup(f"<table style='font-size:12px'>{''.join(baris)}</table>", max_width=320)


def _dasar(batas: gpd.GeoDataFrame) -> folium.Map:
    c = batas.to_crs(batas.estimate_utm_crs()).geometry.iloc[0].centroid
    c = gpd.GeoSeries([c], crs=batas.estimate_utm_crs()).to_crs(4326).iloc[0]
    m = folium.Map(location=[c.y, c.x], zoom_start=13, tiles=None, control_scale=True)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        attr="Esri, HERE, Garmin, © OpenStreetMap contributors", name="Peta dasar terang (Esri)", max_native_zoom=16,
        max_zoom=19, show=True
    ).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri World Imagery", name="Citra satelit (Esri)", max_zoom=19, show=False).add_to(m)
    folium.GeoJson(batas.to_crs(4326).__geo_interface__, name="Batas wilayah",
                   style_function=lambda f: {"color": "#222", "weight": 2.5, "dashArray": "6 4", "fill": False}
                   ).add_to(m)
    minx, miny, maxx, maxy = batas.to_crs(4326).total_bounds
    m.fit_bounds([[miny, minx], [maxy, maxx]])
    return m


def _tambahan(m, layer_tambahan):
    for i, (nama, g) in enumerate((layer_tambahan or {}).items()):
        w = WARNA_TAMBAHAN[i % len(WARNA_TAMBAHAN)]
        g = g.to_crs(4326)
        kol = [c for c in g.columns if c != "geometry"][:8]
        fg = folium.FeatureGroup(name=f"[Data] {nama}")
        folium.GeoJson(
            g.__geo_interface__,
            style_function=lambda f, w=w: {"color": w, "weight": 2, "fillOpacity": 0.15},
            marker=folium.CircleMarker(radius=5, color=w, fill=True, fill_opacity=0.9),
            tooltip=folium.GeoJsonTooltip(fields=kol) if kol else None,
        ).add_to(fg)
        fg.add_to(m)


def peta_awal(batas: gpd.GeoDataFrame, layer_tambahan=None) -> str:
    m = _dasar(batas)
    _tambahan(m, layer_tambahan)
    folium.LayerControl(collapsed=True).add_to(m)
    plugins.Fullscreen().add_to(m)
    return m.get_root().render()


def peta_analisis(h: HasilAnalisis, batas: gpd.GeoDataFrame, keyword: str, layer_tambahan=None) -> str:
    m = _dasar(batas)
    titik = h.titik.to_crs(4326)

    # choropleth kepadatan (kuantil)
    u = h.unit.to_crs(4326)
    q = np.unique(np.quantile(u["kepadatan_km2"], [0, .2, .4, .6, .8, 1]))

    def warna(v):
        if len(q) < 2:
            return PALET[0]
        return PALET[min(len(PALET) - 1, int(np.searchsorted(q[1:-1], v, side="right")))]

    kol_u = [c for c in ["nama", "jumlah", "luas_km2", "kepadatan_km2", "rating_rata2", "gi_z", "gi_kelas"] if c in u]
    u_show = u.copy()
    for c in ("luas_km2", "kepadatan_km2"):
        u_show[c] = u_show[c].round(2)
    folium.GeoJson(u_show.__geo_interface__, name=f"Kepadatan per unit ({h.jenis_unit})", show=False,
                   style_function=lambda f: {"fillColor": warna(f["properties"]["kepadatan_km2"]), "color": "#777",
                                             "weight": 0.5, "fillOpacity": 0.65},
                   tooltip=folium.GeoJsonTooltip(fields=kol_u)).add_to(m)
    folium.GeoJson(u_show.__geo_interface__, name="Hotspot Getis-Ord Gi*", show=True,
                   style_function=lambda f: {"fillColor": WARNA_GI.get(f["properties"]["gi_kelas"], "#fff"),
                                             "color": "#999", "weight": 0.4,
                                             "fillOpacity": 0 if f["properties"]["gi_kelas"] == "Tidak signifikan" else 0.6},
                   tooltip=folium.GeoJsonTooltip(fields=kol_u)).add_to(m)

    if len(titik):
        plugins.HeatMap(np.c_[titik.geometry.y, titik.geometry.x].tolist(), name="Heatmap kepadatan kernel",
                        radius=22, blur=18, show=False).add_to(m)
    folium.GeoJson(h.cakupan.to_crs(4326).__geo_interface__, name=f"Jangkauan {h.param['radius_layan_m']:.0f} m",
                   show=False, style_function=lambda f: {"color": "#2b8a3e", "fillColor": "#4daf4a",
                                                         "weight": 1, "fillOpacity": 0.25}).add_to(m)
    if len(h.kurang_layan):
        folium.GeoJson(h.kurang_layan.to_crs(4326).__geo_interface__, name="Area kurang terlayani (gap pasar)",
                       show=False, style_function=lambda f: {"color": "#d7191c", "fillColor": "#d7191c",
                                                             "weight": 1, "fillOpacity": 0.25, "dashArray": "4"}
                       ).add_to(m)
    if h.elips is not None:
        fg = folium.FeatureGroup(name="Elips deviasi standar & pusat rata-rata")
        folium.GeoJson(h.elips.to_crs(4326).__geo_interface__,
                       style_function=lambda f: {"color": "#0570b0", "weight": 2, "dashArray": "6", "fill": False}
                       ).add_to(fg)
        p = h.pusat.to_crs(4326).geometry.iloc[0]
        folium.Marker([p.y, p.x], tooltip="Pusat rata-rata", icon=folium.Icon(color="blue", icon="star")).add_to(fg)
        fg.add_to(m)

    kol = ["nama", "kategori", "alamat", "rating", "jml_ulasan", "jam_buka", "telepon", "unit",
           "jarak_tetangga_m", "sumber", "url"]
    cl = plugins.MarkerCluster(name=f"Titik {keyword} (cluster)", show=False)
    fg = folium.FeatureGroup(name=f"Titik {keyword} ({len(titik)})")
    for _, r in titik.iterrows():
        rating = r.get("rating")
        warna_t = "#1a9850" if rating and rating >= 4.5 else "#fc8d59" if rating and rating < 4.0 else "#d7301f"
        for tgt in (fg, cl):
            folium.CircleMarker([r.geometry.y, r.geometry.x], radius=5, color="white", weight=1, fill=True,
                                fill_color=warna_t, fill_opacity=0.95, tooltip=str(r["nama"]),
                                popup=_popup(r, kol)).add_to(tgt)
    fg.add_to(m)
    cl.add_to(m)
    _tambahan(m, layer_tambahan)

    legend = f"""
    <div style="position:fixed;bottom:22px;left:10px;z-index:9999;background:#fff;padding:8px 10px;
         border:1px solid #999;border-radius:6px;font:12px sans-serif;line-height:1.5">
      <b>Titik {html.escape(keyword)}</b><br>
      <span style="color:#1a9850">●</span> rating ≥ 4,5 &nbsp;
      <span style="color:#d7301f">●</span> 4,0–4,5 / tanpa rating &nbsp;
      <span style="color:#fc8d59">●</span> &lt; 4,0<br>
      <b>Gi*</b> {' '.join(f'<span style="background:{c};border:1px solid #999">&nbsp;&nbsp;&nbsp;</span>'
                           for c in WARNA_GI.values())} panas→dingin
    </div>"""
    m.get_root().html.add_child(folium.Element(legend))
    folium.LayerControl(collapsed=True).add_to(m)
    plugins.Fullscreen().add_to(m)
    plugins.MeasureControl(primary_length_unit="meters", primary_area_unit="sqmeters").add_to(m)
    plugins.MousePosition(position="bottomright", separator=" | ", num_digits=5).add_to(m)
    return m.get_root().render()
