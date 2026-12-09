"""Bacaan metode analisis: ringkasan, langkah, rumus, interpretasi, dan sumber jurnal.

Isi METODE mengikuti persis cara aplikasi ini menghitung (lihat geoscrape/analisis.py),
sehingga bisa langsung dikutip untuk bab metodologi.
"""
from __future__ import annotations

import math
from urllib.parse import quote_plus

def doi(d: str) -> str:
    return f"https://doi.org/{d}"


def scholar(q: str) -> str:
    return f"https://scholar.google.com/scholar?q={quote_plus(q)}"


METODE: list[dict] = [
    {
        "kunci": "data",
        "judul": "Pengumpulan & pembersihan data titik (scraping POI)",
        "ikon": "travel_explore",
        "ringkasan": (
            "Lokasi objek apa pun (fasilitas publik, tempat usaha, tempat ibadah, dll.) dikumpulkan dari Google Maps dan OpenStreetMap. Data ini termasuk "
            "data geografis sukarela/komersial, sehingga kelengkapannya bergantung pada seberapa aktif objek "
            "didaftarkan daring. Karena itu data mentah dibersihkan dulu sebelum dianalisis."),
        "langkah": [
            "Batas wilayah diambil dari OpenStreetMap (Nominatim) lalu dibagi menjadi ubin pencarian (default 2 km).",
            "Setiap ubin dicari dengan kata kunci; koordinat diambil dari URL tempat (`!3d lintang !4d bujur`).",
            "Duplikat dihapus berdasarkan ID tempat; titik di luar batas dibuang (predikat *covers*).",
            "Filter relevansi: nama/kategori harus memuat kata kunci atau sinonim bakunya (mis. SD, SDN, MI).",
            "Entri ganda OSM–Google (nama sama, berjarak < 25 m) digabung menjadi satu titik.",
        ],
        "rumus": ["titik_final = unik(ID) ∩ di_dalam(batas) ∩ relevan(kata kunci) − ganda(< 25 m)"],
        "interpretasi": (
            "Hasil scraping mencerminkan objek yang *terdaftar daring*, bukan sensus lapangan. Sebutkan bias "
            "keterwakilan ini di keterbatasan penelitian dan, bila perlu, validasi dengan data instansi "
            "(mis. Dapodik untuk sekolah)."),
        "referensi": [
            ("Haklay, M. (2010). How good is volunteered geographical information? A comparative study of "
             "OpenStreetMap and Ordnance Survey datasets. Environment and Planning B, 37(4), 682–703.",
             doi("10.1068/b35097")),
            ("Barrington-Leigh, C., & Millard-Ball, A. (2017). The world's user-generated road map is more than "
             "80% complete. PLOS ONE, 12(8), e0180698.", doi("10.1371/journal.pone.0180698")),
        ],
    },
    {
        "kunci": "proyeksi",
        "judul": "Sistem proyeksi UTM untuk pengukuran",
        "ikon": "public",
        "ringkasan": (
            "Semua jarak dan luas dihitung dalam proyeksi Universal Transverse Mercator (satuan meter) pada zona "
            "tempat wilayah berada, bukan dalam derajat. Distorsi UTM di dalam satu zona sangat kecil untuk "
            "wilayah setingkat kota/kabupaten."),
        "langkah": [
            "Zona UTM ditentukan dari bujur pusat wilayah: zona = ⌊(bujur + 180) / 6⌋ + 1.",
            "Belahan selatan memakai EPSG:327zz, utara EPSG:326zz (datum WGS 1984).",
            "Titik dan batas ditransformasi ke CRS tersebut sebelum buffer, jarak, luas, dan grid dihitung.",
        ],
        "rumus": ["zona = floor((λ + 180) / 6) + 1", "EPSG = 32700 + zona  (lintang selatan)"],
        "interpretasi": "Indonesia mencakup zona 46–54; Pulau Jawa umumnya zona 48 S–49 S.",
        "referensi": [
            ("Snyder, J. P. (1987). Map Projections — A Working Manual. U.S. Geological Survey Professional "
             "Paper 1395.", doi("10.3133/pp1395")),
        ],
    },
    {
        "kunci": "unit",
        "judul": "Unit analisis: grid heksagon / batas administrasi",
        "ikon": "hexagon",
        "ringkasan": (
            "Statistik autokorelasi (Moran's I, Gi*) membutuhkan unit area. Jika batas kecamatan/kelurahan "
            "lengkap di OSM, unit itu dipakai; jika tidak, wilayah dibagi menjadi grid heksagon berukuran sama. "
            "Heksagon dipilih karena jarak antarpusat tetangga seragam dan bias tepi lebih kecil dibanding persegi."),
        "langkah": [
            "Heksagon *flat-top* dibuat dengan jarak antarsisi = ukuran sel (default 1000 m), lalu dipotong batas.",
            "Sel yang luasnya < 5% heksagon penuh dibuang agar tidak ada sel serpihan.",
            "Jumlah titik per sel dihitung dengan *spatial join* (predikat within); kepadatan = jumlah / luas.",
            "Ketetanggaan ditentukan secara *contiguity* (sel yang bersentuhan sisi/sudut, toleransi 1 m).",
        ],
        "rumus": ["r = d / √3   (d = jarak antarsisi, r = jari-jari sudut)",
                  "luas heksagon = (3√3 / 2) · r²",
                  "kepadatan_i = jumlah_i / luas_i  (titik/km²)"],
        "interpretasi": (
            "Hasil bergantung pada ukuran dan bentuk unit (Modifiable Areal Unit Problem). Uji beberapa ukuran "
            "sel (mis. 500, 750, 1000 m) untuk melihat apakah kesimpulan tetap stabil."),
        "referensi": [
            ("Birch, C. P. D., Oom, S. P., & Beecham, J. A. (2007). Rectangular and hexagonal grids used for "
             "observation, experiment and simulation in ecology. Ecological Modelling, 206(3–4), 347–359.",
             doi("10.1016/j.ecolmodel.2007.03.041")),
            ("Openshaw, S. (1984). The Modifiable Areal Unit Problem. CATMOG 38. Norwich: Geo Books.",
             scholar("Openshaw 1984 The Modifiable Areal Unit Problem CATMOG 38")),
        ],
    },
    {
        "kunci": "nni",
        "judul": "Nearest Neighbour Index (Clark–Evans)",
        "ikon": "scatter_plot",
        "ringkasan": (
            "Mengukur pola sebaran titik dengan membandingkan rata-rata jarak setiap titik ke tetangga terdekatnya "
            "terhadap jarak yang diharapkan bila titik tersebar acak (proses Poisson) pada luas wilayah yang sama."),
        "langkah": [
            "Hitung jarak Euclidean setiap titik ke titik lain terdekat (dalam meter, CRS UTM).",
            "Rata-ratakan menjadi jarak teramati r̄ₒ.",
            "Hitung jarak harapan acak r̄ₑ dari kepadatan n/A.",
            "R = r̄ₒ / r̄ₑ, lalu uji signifikansi dengan z (α = 0,05; |z| > 1,96).",
        ],
        "rumus": ["r̄ₒ = (1/n) · Σ dᵢ",
                  "r̄ₑ = 0,5 / √(n / A)",
                  "SE = 0,26136 / √(n² / A)",
                  "R = r̄ₒ / r̄ₑ        z = (r̄ₒ − r̄ₑ) / SE"],
        "interpretasi": (
            "R < 1 dan z < −1,96 → mengelompok; R ≈ 1 → acak; R > 1 dan z > 1,96 → menyebar/teratur "
            "(maksimum teoretis 2,149). NNI peka terhadap luas wilayah: batas yang memuat area kosong luas "
            "(hutan, sawah) cenderung membuat R kecil."),
        "referensi": [
            ("Clark, P. J., & Evans, F. C. (1954). Distance to nearest neighbor as a measure of spatial "
             "relationships in populations. Ecology, 35(4), 445–453.", doi("10.2307/1931034")),
        ],
    },
    {
        "kunci": "moran",
        "judul": "Autokorelasi spasial global — Moran's I",
        "ikon": "grid_on",
        "ringkasan": (
            "Menguji apakah nilai jumlah titik per unit cenderung mirip dengan tetangganya (mengelompok), "
            "berlawanan (papan catur), atau acak di seluruh wilayah."),
        "langkah": [
            "Bentuk matriks bobot W dari ketetanggaan contiguity, distandardisasi baris (Σⱼ wᵢⱼ = 1).",
            "Hitung simpangan zᵢ = xᵢ − x̄ untuk jumlah titik per unit.",
            "Hitung I dari perkalian silang simpangan unit dengan rata-rata simpangan tetangganya.",
            "Uji signifikansi dengan 499 permutasi acak (pseudo p-value), bukan asumsi normal.",
        ],
        "rumus": ["I = (N / S₀) · Σᵢ Σⱼ wᵢⱼ zᵢ zⱼ / Σᵢ zᵢ²",
                  "E[I] = −1 / (N − 1)",
                  "p = (M + 1) / (499 + 1)   M = jumlah permutasi yang seekstrem I"],
        "interpretasi": (
            "I > E[I] dan p < 0,05 → autokorelasi positif (unit padat bertetangga dengan unit padat). "
            "I < E[I] signifikan → pola papan catur. Moran's I bersifat global; lokasi kluster dilihat lewat Gi*."),
        "referensi": [
            ("Moran, P. A. P. (1950). Notes on continuous stochastic phenomena. Biometrika, 37(1/2), 17–23.",
             doi("10.2307/2332142")),
            ("Anselin, L. (1995). Local indicators of spatial association — LISA. Geographical Analysis, 27(2), "
             "93–115.", doi("10.1111/j.1538-4632.1995.tb00338.x")),
            ("Anselin, L. (1988). Spatial Econometrics: Methods and Models. Dordrecht: Kluwer/Springer.",
             doi("10.1007/978-94-015-7799-1")),
        ],
    },
    {
        "kunci": "gi",
        "judul": "Analisis hotspot — Getis-Ord Gi*",
        "ikon": "local_fire_department",
        "ringkasan": (
            "Statistik lokal yang menandai unit beserta tetangganya yang jumlah titiknya jauh lebih tinggi "
            "(hotspot) atau lebih rendah (coldspot) dari rata-rata wilayah. Nilai Gi* adalah skor z."),
        "langkah": [
            "Untuk tiap unit i, jumlahkan nilai unit i sendiri dan semua tetangganya (bobot biner, wᵢᵢ = 1).",
            "Bandingkan dengan nilai yang diharapkan bila rata-rata wilayah berlaku merata.",
            "Bagi dengan simpangan baku sehingga hasilnya skor z.",
            "Klasifikasi: |z| ≥ 1,645 (90%), ≥ 1,96 (95%), ≥ 2,576 (99%); tanda + hotspot, − coldspot.",
        ],
        "rumus": ["Gᵢ* = (Σⱼ wᵢⱼ xⱼ − x̄ Σⱼ wᵢⱼ) / ( S · √[(n Σⱼ wᵢⱼ² − (Σⱼ wᵢⱼ)²) / (n − 1)] )",
                  "x̄ = Σ xⱼ / n        S = √(Σ xⱼ² / n − x̄²)"],
        "interpretasi": (
            "Hotspot = konsentrasi titik (tempat usaha: pasar jenuh/persaingan; fasilitas: konsentrasi layanan). "
            "Coldspot = kekosongan yang signifikan, kandidat peluang pasar atau prioritas pemerataan fasilitas. "
            "Banyak unit diuji sekaligus, jadi sebagian kecil hasil 90% bisa kebetulan; utamakan kelas 95–99%."),
        "referensi": [
            ("Getis, A., & Ord, J. K. (1992). The analysis of spatial association by use of distance statistics. "
             "Geographical Analysis, 24(3), 189–206.", doi("10.1111/j.1538-4632.1992.tb00261.x")),
            ("Ord, J. K., & Getis, A. (1995). Local spatial autocorrelation statistics: distributional issues "
             "and an application. Geographical Analysis, 27(4), 286–306.",
             doi("10.1111/j.1538-4632.1995.tb00912.x")),
        ],
    },
    {
        "kunci": "kde",
        "judul": "Kepadatan kernel (Kernel Density Estimation)",
        "ikon": "blur_on",
        "ringkasan": (
            "Mengubah titik menjadi permukaan kepadatan kontinu: setiap titik 'disebar' dengan kernel Gaussian, "
            "lalu semua sumbangan dijumlahkan pada grid 100 m. Hasilnya peta panas dalam satuan titik/km²."),
        "langkah": [
            "Tentukan bandwidth h dengan aturan Silverman dari simpangan baku koordinat, dibatasi 150–1500 m.",
            "Buat grid sel 100 m di atas wilayah.",
            "Untuk setiap sel, jumlahkan kernel Gaussian dari semua titik sesuai jaraknya.",
            "Konversi ke titik/km² dan sembunyikan sel di luar batas wilayah.",
        ],
        "rumus": ["f(s) = Σᵢ  1 / (2π h²) · exp( −‖s − sᵢ‖² / (2h²) )   × 10⁶ (per km²)",
                  "h = 1,06 · σ · n^(−1/5)     σ = √[(σₓ² + σᵧ²) / 2]"],
        "interpretasi": (
            "KDE bersifat deskriptif (tidak ada uji signifikansi). Bandwidth kecil menonjolkan kluster lokal; "
            "bandwidth besar menghaluskan pola regional. Gunakan bersama Gi* untuk menyimpulkan hotspot."),
        "referensi": [
            ("Silverman, B. W. (1986). Density Estimation for Statistics and Data Analysis. London: "
             "Chapman & Hall.", doi("10.1201/9781315140919")),
            ("Rosenblatt, M. (1956). Remarks on some nonparametric estimates of a density function. "
             "The Annals of Mathematical Statistics, 27(3), 832–837.", doi("10.1214/aoms/1177728190")),
        ],
    },
    {
        "kunci": "elips",
        "judul": "Pusat rata-rata & elips deviasi standar",
        "ikon": "track_changes",
        "ringkasan": (
            "Meringkas sebaran titik dengan satu pusat (mean center) dan elips yang menunjukkan arah serta "
            "rentang persebaran (1 simpangan baku, memuat ±63% titik untuk sebaran normal 2D)."),
        "langkah": [
            "Pusat rata-rata = rata-rata koordinat X dan Y.",
            "Hitung kovarians koordinat terhadap pusat.",
            "Arah sumbu panjang = vektor eigen dengan nilai eigen terbesar; dinyatakan sebagai azimut dari utara.",
            "Panjang sumbu = simpangan baku pada arah sumbu tersebut (dikali √2 sesuai konvensi elips SD).",
        ],
        "rumus": ["X̄ = Σ xᵢ / n      Ȳ = Σ yᵢ / n",
                  "tan θ = [ (Σx̃² − Σỹ²) + √((Σx̃² − Σỹ²)² + 4(Σx̃ỹ)²) ] / (2 Σx̃ỹ)",
                  "σₓ = √( 2 Σ (x̃ cos θ − ỹ sin θ)² / n )   σᵧ = √( 2 Σ (x̃ sin θ + ỹ cos θ)² / n )"],
        "interpretasi": (
            "Elips memanjang menunjukkan sebaran mengikuti koridor (jalan arteri, lembah, garis pantai). "
            "Rasio sumbu pendek/panjang mendekati 1 berarti sebaran membulat tanpa arah dominan."),
        "referensi": [
            ("Lefever, D. W. (1926). Measuring geographic concentration by means of the standard deviational "
             "ellipse. American Journal of Sociology, 32(1), 88–94.", doi("10.1086/214027")),
            ("Yuill, R. S. (1971). The standard deviational ellipse; an updated tool for spatial description. "
             "Geografiska Annaler: Series B, 53(1), 28–39.", doi("10.2307/490885")),
        ],
    },
    {
        "kunci": "layanan",
        "judul": "Jangkauan layanan & area kurang terlayani",
        "ikon": "radar",
        "ringkasan": (
            "Mengukur aksesibilitas sederhana berbasis jarak garis lurus: wilayah dianggap terlayani bila berada "
            "dalam radius tertentu (default 500 m ≈ 6–7 menit jalan kaki) dari objek terdekat."),
        "langkah": [
            "Buat buffer radius r di sekeliling setiap titik, gabungkan (union), potong dengan batas wilayah.",
            "Persentase cakupan = luas buffer gabungan / luas wilayah × 100.",
            "Bagi wilayah menjadi heksagon 250 m; hitung jarak pusat tiap sel ke titik terdekat.",
            "Sel dengan jarak > ambang (default 1000 m) digabung menjadi area kurang terlayani.",
        ],
        "rumus": ["Cakupan (%) = luas( ∪ buffer(sᵢ, r) ∩ wilayah ) / luas(wilayah) × 100",
                  "kurang_terlayani = { sel | minᵢ ‖pusat_sel − sᵢ‖ > ambang }"],
        "interpretasi": (
            "Jarak garis lurus lebih pendek dari jarak tempuh jalan sebenarnya, sehingga cakupan cenderung "
            "optimistis. Gabungkan dengan data penduduk untuk menilai kebutuhan, dan sesuaikan radius dengan "
            "standar sektor (mis. pedoman radius pencapaian fasilitas pendidikan/kesehatan)."),
        "referensi": [
            ("Toregas, C., Swain, R., ReVelle, C., & Bergman, L. (1971). The location of emergency service "
             "facilities. Operations Research, 19(6), 1363–1373.", doi("10.1287/opre.19.6.1363")),
            ("Talen, E., & Anselin, L. (1998). Assessing spatial equity: an evaluation of measures of "
             "accessibility to public playgrounds. Environment and Planning A, 30(4), 595–613.",
             doi("10.1068/a300595")),
        ],
    },
    {
        "kunci": "klasifikasi",
        "judul": "Klasifikasi peta: Natural Breaks (Jenks)",
        "ikon": "bar_chart",
        "ringkasan": (
            "Peta kepadatan per unit di layout memakai klasifikasi Natural Breaks: batas kelas dipilih agar "
            "variasi di dalam kelas sekecil mungkin dan perbedaan antarkelas sebesar mungkin."),
        "langkah": [
            "Urutkan nilai kepadatan per unit.",
            "Cari batas kelas (maks. 5 kelas) yang meminimalkan jumlah kuadrat simpangan dalam kelas.",
            "Warnai unit dengan gradasi kuning–merah sesuai kelasnya.",
        ],
        "rumus": ["minimalkan  Σₖ Σ_{i∈k} (xᵢ − x̄ₖ)²"],
        "interpretasi": "Batas kelas khas untuk data ini; tidak bisa dibandingkan langsung antarwilayah/antarwaktu.",
        "referensi": [
            ("Jenks, G. F. (1967). The data model concept in statistical mapping. International Yearbook of "
             "Cartography, 7, 186–190.", scholar("Jenks 1967 The data model concept in statistical mapping")),
        ],
    },
]
NAMA_METODE = {m["kunci"]: m["judul"] for m in METODE}


# ------------------------------------------------------------------ angka dari hasil analisis
def _f(v, d=2):
    return f"{v:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def hitungan(h, kunci: str) -> list[str]:
    """Contoh perhitungan memakai hasil analisis wilayah yang sedang dibuka."""
    if h is None:
        return []
    A = h.luas_km2 * 1e6
    if kunci == "data":
        src = h.titik["sumber"].value_counts().to_dict() if "sumber" in h.titik else {}
        return [f"Titik final dianalisis: **{h.n}**"] + [f"Sumber {k}: {v} titik" for k, v in src.items()]
    if kunci == "proyeksi":
        return [f"CRS pengukuran: **{h.crs_utm}** (UTM, meter)", f"Luas wilayah: {_f(h.luas_km2)} km²"]
    if kunci == "unit":
        u = h.unit
        return [f"Jenis unit: **{h.jenis_unit}**, {len(u)} unit",
                f"Rata-rata titik per unit: {_f(u['jumlah'].mean())}; maksimum {int(u['jumlah'].max())}",
                f"Unit tanpa titik: {int((u['jumlah'] == 0).sum())}"]
    if kunci == "nni" and "R" in h.nni:
        n, o, e = h.nni["n"], h.nni["jarak_obs_m"], h.nni["jarak_harapan_m"]
        se = 0.26136 / math.sqrt(n * n / A)
        return [f"n = {n}, A = {_f(A, 0)} m²",
                f"r̄ₒ = **{_f(o, 1)} m**",
                f"r̄ₑ = 0,5 / √({n} / {_f(A, 0)}) = **{_f(e, 1)} m**",
                f"SE = 0,26136 / √({n}² / A) = {_f(se, 2)} m",
                f"R = {_f(o, 1)} / {_f(e, 1)} = **{_f(h.nni['R'], 3)}**,  z = {_f(h.nni['z'], 2)} → "
                f"**{h.nni['pola']}**"]
    if kunci == "moran" and h.moran.get("I") == h.moran.get("I"):
        m = h.moran
        sig = "signifikan" if m["p"] < 0.05 else "tidak signifikan"
        return [f"N = {len(h.unit)} unit ({h.jenis_unit})",
                f"I = **{_f(m['I'], 3)}**, E[I] = {_f(m['EI'], 3)}",
                f"pseudo-z = {_f(m['z'], 2)}, p = **{_f(m['p'], 3)}** (499 permutasi) → {sig} pada α = 0,05"]
    if kunci == "gi":
        vc = h.unit["gi_kelas"].value_counts()
        out = [f"{k}: {v} unit" for k, v in vc.items()]
        top = h.unit.sort_values("gi_z", ascending=False).head(3)
        out.append("Gi* tertinggi: " + ", ".join(f"{r.nama} (z = {_f(r.gi_z, 2)})" for r in top.itertuples()))
        return out
    if kunci == "kde" and h.kde and h.kde[0] is not None:
        import numpy as np
        dens, (_, _, sel), bw = h.kde
        return [f"Bandwidth h = **{_f(bw, 0)} m** (Silverman, dibatasi 150–1500 m)",
                f"Ukuran sel grid = {sel:.0f} m",
                f"Kepadatan puncak = **{_f(float(np.nanmax(dens)), 2)} titik/km²**, rata-rata "
                f"{_f(float(np.nanmean(dens)), 2)} titik/km²"]
    if kunci == "elips" and h.elips_info:
        e = h.elips_info
        luas = math.pi * e["sumbu_x_m"] * e["sumbu_y_m"] / 1e6
        return [f"Sumbu panjang = **{_f(e['sumbu_panjang_m'], 0)} m**, sumbu pendek = "
                f"**{_f(e['sumbu_pendek_m'], 0)} m**",
                f"Azimut sumbu panjang = {_f(e['rotasi_deg'], 0)}° dari utara",
                f"Rasio pendek/panjang = {_f(e['sumbu_pendek_m'] / e['sumbu_panjang_m'], 2)}; "
                f"luas elips = {_f(luas, 2)} km²"]
    if kunci == "layanan":
        out = [f"Radius layanan r = {h.param['radius_layan_m']:.0f} m → cakupan **{_f(h.persen_cakupan, 1)}%** "
               f"luas wilayah"]
        if len(h.kurang_layan):
            out.append(f"Area > {h.param['ambang_jauh_m']:.0f} m dari titik terdekat: "
                       f"**{_f(h.kurang_layan['luas_km2'].iloc[0], 2)} km²**")
        else:
            out.append(f"Tidak ada area yang berjarak > {h.param['ambang_jauh_m']:.0f} m dari titik terdekat")
        return out
    return []


# ------------------------------------------------------------------ ekspor bacaan
def ke_markdown(h=None, wilayah: str = "", keyword: str = "") -> str:
    out = ["# Metode Analisis Spasial", ""]
    if h is not None:
        out += [f"Wilayah: **{wilayah}** · Objek: **{keyword}** · n = {h.n} titik · CRS {h.crs_utm}", ""]
    semua_ref = []
    for m in METODE:
        out += [f"## {m['judul']}", "", m["ringkasan"], "", "**Langkah analisis**", ""]
        out += [f"{i}. {l}" for i, l in enumerate(m["langkah"], 1)]
        out += ["", "**Rumus**", "", "```"] + m["rumus"] + ["```", "", f"**Interpretasi.** {m['interpretasi']}", ""]
        hit = hitungan(h, m["kunci"])
        if hit:
            out += ["**Perhitungan untuk wilayah ini**", ""] + [f"- {x}" for x in hit] + [""]
        refs = list(m["referensi"])
        out += ["**Sumber**", ""] + [f"- {s} {u}".rstrip() for s, u in refs] + [""]
        semua_ref += refs
    out += ["## Daftar pustaka", ""]
    for s, u in sorted(set(semua_ref)):
        out.append(f"- {s} {u}".rstrip())
    return "\n".join(out) + "\n"
