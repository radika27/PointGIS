<p align="center">
  <img src="data/aset/pointgis_logo.png" width="120" alt="Logo PointGis">
</p>

<h1 align="center">PointGis</h1>

<p align="center">
  <b>Scraping Titik Lokasi + Analisis Spasial Wilayah</b><br>
  Kumpulkan titik lokasi apa pun — sekolah, masjid, apotek, warung, bengkel — dari Google Maps dan
  OpenStreetMap, analisis pola sebarannya per wilayah, lalu cetak petanya dengan gaya BIG.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%2B-1d5f96?logo=python&logoColor=white">
  <img alt="NiceGUI" src="https://img.shields.io/badge/UI-NiceGUI-2fa8de">
  <img alt="GeoPandas" src="https://img.shields.io/badge/GIS-GeoPandas-173a5e">
  <img alt="Playwright" src="https://img.shields.io/badge/Scraping-Playwright-0cb4fc">
</p>

![Tab Panduan PointGis](docs/gambar/01_panduan_langkah.jpg)

## Daftar isi

- [Fitur](#fitur)
- [Tampilan aplikasi](#tampilan-aplikasi)
- [Contoh output: warung bakso di Kota Surakarta](#contoh-output-warung-bakso-di-kota-surakarta)
- [Kebutuhan sistem](#kebutuhan-sistem)
- [Instalasi & menjalankan](#instalasi--menjalankan)
- [Cara pakai](#cara-pakai)
- [Cara kerja scraping](#cara-kerja-scraping)
- [Metode analisis](#metode-analisis)
- [Format data](#format-data)
- [Struktur proyek](#struktur-proyek)
- [Etika & keterbatasan](#etika--keterbatasan)

## Fitur

| Fitur | Keterangan |
|---|---|
| **Panduan interaktif** | Tab tersendiri berisi langkah kerja, cek perangkat & jaringan, simulasi cara kerja scraping, dan contoh output nyata. |
| **Scraping titik lokasi** | Google Maps (browser Chromium tanpa layar, dipindai per ubin) + OpenStreetMap (Overpass API). Bisa untuk objek apa pun, bukan hanya tempat usaha. |
| **Pembersihan data** | Buang duplikat dan titik di luar batas wilayah, saring yang relevan dengan sinonim (mis. *sekolah dasar* → SD/SDN/MI), dan gabungkan entri OSM–Google yang sama. |
| **Analisis spasial** | Kepadatan, Nearest Neighbour Index, Moran's I, hotspot Getis-Ord Gi\*, kernel density, elips deviasi standar, jangkauan layanan, dan area kurang terlayani. |
| **Interpretasi otomatis** | Narasi gaya laporan yang istilahnya menyesuaikan jenis objek: fasilitas publik, tempat usaha, atau umum. |
| **Tambah data (Add Data)** | Unggah SHP, KML, GeoJSON, GPKG, DXF, atau CSV/XLSX sebagai layer pembanding atau sebagai titik yang dianalisis. |
| **Ekspor** | Excel, CSV, Shapefile, GeoJSON, KML, GeoPackage, dan DXF (UTM, untuk AutoCAD). |
| **Layout peta gaya BIG** | A4/A3, PNG 300 dpi + PDF, lengkap dengan grid derajat-menit-detik, legenda, diagram lokasi, statistik, dan logo. |
| **Metode & Referensi** | Ringkasan tiap metode: langkah, rumus, cara membaca hasil, perhitungan untuk wilayah Anda, dan tautan jurnal (DOI). |
| **Indikator proses** | Kartu progres dengan persentase per ubin, estimasi waktu, dan tombol berhenti. |

## Tampilan aplikasi

### Panduan

Tab **Panduan** terbuka saat aplikasi pertama kali dibuka. Ikon alur di banner dan tombol **Buka …** di tiap
langkah langsung membuka bagian terkait di panel kiri.

| Kebutuhan & cek perangkat | Cara kerja scraping |
|---|---|
| ![Kebutuhan](docs/gambar/02_panduan_kebutuhan.jpg) | ![Cara kerja scraping](docs/gambar/03_panduan_scraping.jpg) |
| Tombol **Cek sekarang** menguji koneksi ke Nominatim, Overpass, Google Maps, dan basemap, lalu memeriksa Chromium, Python, RAM, dan ruang disk. | Simulasi ubin bergerak mengikuti bentuk wilayah yang dimuat. Slider ukuran ubin terhubung ke pengaturan scraping dan memperbarui perkiraan waktu. |

| Contoh output | Galeri layout & format ekspor |
|---|---|
| ![Contoh output](docs/gambar/04_panduan_output.jpg) | ![Galeri layout](docs/gambar/05_panduan_output_layout.jpg) |

### Peta interaktif

Titik diwarnai menurut rating, dengan layer hotspot Gi\*, kepadatan, jangkauan layanan, elips, dan pusat rata-rata
yang bisa dinyalakan atau dimatikan. Klik titik untuk melihat nama, rating, alamat, dan tautan Google Maps.

![Peta interaktif](docs/gambar/06_peta.jpg)

### Tabel data

![Tabel data](docs/gambar/07_tabel.jpg)

### Statistik & interpretasi

| Ringkasan + narasi otomatis | Grafik |
|---|---|
| ![Statistik](docs/gambar/08_statistik.jpg) | ![Grafik statistik](docs/gambar/09_statistik_lanjut.jpg) |

### Layout peta siap cetak

Isi layout diatur lewat card di sebelah kiri: preset tema, judul, logo, layer, basemap, elemen peta, diagram
lokasi provinsi, kertas, dan skala.

![Layout](docs/gambar/10_layout.jpg)

### Metode & Referensi

![Metode & Referensi](docs/gambar/11_metode.jpg)

## Contoh output: warung bakso di Kota Surakarta

Hasil satu kali proses untuk kata kunci **warung bakso** di **Kota Surakarta** (46,48 km²):

```
862 data mentah → 482 di dalam batas → 470 relevan → 469 titik final
```

| Indikator | Nilai | Arti |
|---|---|---|
| Nearest Neighbour Index (R) | 0,904 | mengelompok (R < 1) |
| Moran's I | 0,118 (p = 0,028) | autokorelasi spasial positif yang signifikan |
| Hotspot Getis-Ord Gi\* | 14 unit | konsentrasi signifikan di pusat kota |
| Cakupan layanan 500 m | 97,9 % | hampir seluruh wilayah terjangkau |

| Sebaran titik + elips | Kepadatan per unit | Hotspot Getis-Ord Gi* |
|---|---|---|
| ![Sebaran](data/aset/contoh/layout_sebaran.jpg) | ![Kepadatan](data/aset/contoh/layout_kepadatan.jpg) | ![Hotspot](data/aset/contoh/layout_hotspot.jpg) |

| Kepadatan kernel | Jangkauan layanan | Peta interaktif |
|---|---|---|
| ![KDE](data/aset/contoh/layout_kde.jpg) | ![Layanan](data/aset/contoh/layout_layanan.jpg) | ![Peta interaktif](data/aset/contoh/peta_interaktif.jpg) |

## Kebutuhan sistem

| Kebutuhan | Keterangan |
|---|---|
| Koneksi internet stabil | Dipakai untuk batas wilayah (Nominatim), data OSM (Overpass), pencarian Google Maps, dan basemap. |
| RAM ≥ 4 GB (disarankan 8 GB) | Browser Chromium berjalan di belakang saat scraping, ditambah perhitungan analisis. |
| Python 3.11+ | Paket di `requirements.txt`. |
| Chromium Playwright | Dipasang sekali dengan `python -m playwright install chromium`. |
| Waktu | Kota kecil ± 2–5 menit; kabupaten luas bisa lebih dari 30 menit dengan ubin kecil. |

Semua kebutuhan ini bisa dicek langsung dari tab **Panduan → Kebutuhan → Cek sekarang**.

## Instalasi & menjalankan

```powershell
git clone https://github.com/radika27/PointGIS.git
cd PointGIS
python -m pip install -r requirements.txt
python -m playwright install chromium
python -X utf8 app.py
```

Buka http://localhost:8517 di browser. Di Windows, aplikasi juga bisa dijalankan dengan klik dua kali
`Jalankan GeoScrape.cmd`.

## Cara pakai

1. **Wilayah studi**: ketik nama kota/kabupaten lengkap dengan provinsi (mis. *Kota Magelang, Jawa Tengah*),
   lalu klik **Muat batas wilayah**. Batas kecamatan/kelurahan dicari otomatis di latar belakang.
2. **Scraping**: isi kata kunci (mis. *sekolah dasar*, *apotek*, *warung bakso*), pilih Google Maps dan/atau
   OpenStreetMap, atur ukuran ubin, lalu klik **Mulai scraping**.
3. **Analisis spasial** berjalan otomatis setelah scraping. Ubah ukuran heksagon, radius layanan, atau ambang
   jarak, lalu klik **Jalankan analisis** untuk menghitung ulang.
4. **Tambah data (opsional)**: unggah layer pembanding (jalan, sungai, batas desa), atau aktifkan
   **Jadikan titik untuk dianalisis** bila Anda sudah punya data titik sendiri.
5. **Ekspor** hasil ke format GIS/Excel.
6. **Layout**: atur isi peta di tab Layout, klik **Buat layout**, lalu unduh PNG 300 dpi atau PDF.

## Cara kerja scraping

```mermaid
flowchart LR
    A[Batas wilayah<br>Nominatim] --> B[Dibagi menjadi ubin<br>N × N km]
    B --> C[Cari kata kunci<br>di tiap ubin]
    C --> D[Gulir daftar hasil]
    D --> E[Baca kartu:<br>nama, rating, kategori,<br>alamat, jam buka]
    E --> F[Koordinat dari URL<br>!3d lintang · !4d bujur]
    G[OpenStreetMap<br>Overpass API] --> H
    F --> H[Gabung & bersihkan]
    H --> I[Titik siap dianalisis]
```

- Google Maps hanya menampilkan sekitar 120 hasil per pencarian. Karena itu wilayah dipotong menjadi ubin dan
  setiap ubin dicari terpisah, supaya wilayah luas tidak kehilangan titik dan sampelnya merata.
- Koordinat dibaca dari tautan tempat (`!3d` = lintang, `!4d` = bujur).
- Pembersihan: hapus duplikat ID, buang titik di luar batas (predikat `covers`), saring relevansi dengan
  sinonim, lalu gabungkan entri OSM–Google bernama sama yang berjarak kurang dari 25 m.

## Metode analisis

Semua pengukuran memakai CRS UTM lokal dalam meter (Surakarta = EPSG:32749). Unit analisis adalah batas
kecamatan/kelurahan bila tersedia di OSM, atau grid heksagon bila tidak.

| Metode | Kegunaan | Referensi utama |
|---|---|---|
| Kepadatan per unit | jumlah titik/km² per kecamatan, kelurahan, atau heksagon | Birch dkk. (2007), [doi](https://doi.org/10.1016/j.ecolmodel.2007.03.041) |
| Nearest Neighbour Index | pola mengelompok, acak, atau menyebar | Clark & Evans (1954), [doi](https://doi.org/10.2307/1931034) |
| Global Moran's I | autokorelasi spasial antarunit (uji permutasi 499×) | Moran (1950), [doi](https://doi.org/10.2307/2332142) |
| Getis-Ord Gi\* | hotspot/coldspot pada tingkat 90/95/99 % | Getis & Ord (1992), [doi](https://doi.org/10.1111/j.1538-4632.1992.tb00261.x) |
| Kernel density | permukaan kepadatan (Gaussian, bandwidth Silverman) | Silverman (1986), [doi](https://doi.org/10.1201/9781315140919) |
| Elips deviasi standar | pusat rata-rata dan arah sebaran | Lefever (1926), [doi](https://doi.org/10.1086/214027) |
| Jangkauan layanan | cakupan buffer dan area kurang terlayani | Toregas dkk. (1971), [doi](https://doi.org/10.1287/opre.19.6.1363) |
| Natural Breaks (Jenks) | klasifikasi warna peta | Jenks (1967) |

Rumus, langkah, dan cara membaca tiap metode ada di tab **Metode & Referensi** dan bisa diunduh sebagai `.md`.

## Format data

| Arah | Format |
|---|---|
| Impor (Add Data) | KML, DXF, SHP (`.zip` atau `.shp+.shx+.dbf+.prj` sekaligus), GeoJSON, GPKG, CSV/XLSX dengan kolom `lat` & `lon` |
| Ekspor data | XLSX (semua tabel + interpretasi), CSV, GeoJSON, KML, Shapefile, GeoPackage, DXF (UTM) |
| Ekspor layout | PNG 300 dpi, PDF |
| Bacaan metode | Markdown (`.md`) |

File tanpa CRS (mis. DXF) memakai CRS yang Anda isi. CRS tidak pernah ditebak.

## Struktur proyek

```
app.py                     antarmuka NiceGUI (panel kiri, tab, proses)
geoscrape/panduan.py       tab Panduan: langkah, cek kebutuhan, simulasi scraping, contoh output
geoscrape/wilayah.py       Nominatim + Overpass (batas & sub-wilayah)
geoscrape/scrape_gmaps.py  scraper Google Maps (Playwright)
geoscrape/scrape_osm.py    scraper OpenStreetMap (Overpass) + sinonim kata kunci
geoscrape/analisis.py      statistik spasial + interpretasi otomatis
geoscrape/metode.py        bacaan metode & referensi jurnal
geoscrape/peta.py          peta web interaktif (folium/Leaflet)
geoscrape/layout.py        layout peta cetak gaya BIG (matplotlib)
geoscrape/io_data.py       impor/ekspor format GIS
data/aset/                 logo dan contoh output
data/provinsi/             batas provinsi untuk diagram lokasi (geoBoundaries/OSM)
docs/gambar/               screenshot untuk README
output/                    hasil scraping, ekspor, dan layout (tidak ikut di repo)
```

## Etika & keterbatasan

- Scraping Google Maps hanya mengambil data yang tampil publik. Gunakan untuk riset atau non-komersial, dengan
  jeda yang wajar, patuhi ketentuan layanan sumber data, dan cantumkan sumbernya di peta/laporan.
- Data hasil scraping hanya merekam objek yang terdaftar daring, jadi ada bias keterwakilan. Bila perlu,
  validasi dengan data instansi (mis. Dapodik untuk sekolah).
- Hasil analisis berbasis grid bergantung pada ukuran sel (Modifiable Areal Unit Problem).
