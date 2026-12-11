# Analitik Sentimen Ulasan 21 Rumah Sakit Surabaya Timur

Proyek Big Data *end-to-end*: **crawl ulasan Google Maps → analisis sentimen AI (LLM lokal) → dashboard Power BI**.

Pipeline berjalan otomatis setiap 12 jam, menyimpan hasil ke PostgreSQL, dan menyajikan 3 halaman dashboard Power BI yang siap dipakai untuk pengambilan keputusan.

| Ringkasan | Nilai |
|---|---|
| Rumah sakit | **21** (Surabaya Timur) |
| Total ulasan dianalisis | **428** |
| Rentang ulasan | 2021-12-11 → 2026-12-10 |
| Sentimen | **317 positif / 13 netral / 98 negatif** |
| Net Sentiment Score (NSS) | **+0.5117** |
| Rata-rata rating bintang | **4.1542** |
| Aspek terburuk | `antrean_bpjs` (−0.600, 22 ulasan) |
| Aspek terbanyak | `pelayanan_nakes` (312 ulasan, +0.578) |

> **NSS = (positif − negatif) / total = (317 − 98) / 428 = +0.5117**

---

## 1. Yang Perlu Disiapkan

| Kebutuhan | Versi / Catatan |
|---|---|
| Windows 10/11 | Skrip PowerShell ditulis untuk Windows |
| Python | 3.10+ |
| Docker Desktop | Untuk PostgreSQL 16 + n8n |
| Power BI Desktop | Versi terbaru (mendukung PBIP) |
| n8n | Sudah termasuk di `docker-compose.yml` (v2.48.5) |
| 9Router | Server LLM lokal di `http://127.0.0.1:20128` |

---

## 2. Cara Menjalankan

### Langkah 1 — Clone & siapkan konfigurasi

```powershell
git clone https://github.com/Aman03-l/fp_bigdata.git
cd fp_bigdata
Copy-Item .env.example .env
notepad .env
```

Isi nilai di `.env`. Untuk membuat token acak:

```powershell
python -c "import secrets;print(secrets.token_urlsafe(36))"
```

> ⚠️ File `.env` **tidak pernah** ikut ke Git (sudah diblokir `.gitignore`).

### Langkah 2 — Nyalakan database & n8n

```powershell
docker compose up -d
docker compose ps
```

Tunggu hingga `big-data-db` berstatus **healthy** (sekitar 10–20 detik). Skema tabel dan 21 rumah sakit otomatis dibuat oleh `00-init.sql` + `schema.sql`.

Cek isi database:

```powershell
docker exec big-data-db psql -U n8n -d analytics -c "SELECT COUNT(*) FROM analytics.raw_posts;"
```

### Langkah 3 — Pasang dependensi Python

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

### Langkah 4 — (Opsional) Crawl data baru

Data hasil crawl **sudah disertakan** di `data_export/`, jadi langkah ini boleh dilewati.

Jika ingin crawl ulang:

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe scrape_all_real_maps.py --mode headed
```

Catatan penting:

- **Wajib `--mode headed`.** Mode headless dibatasi Google hanya 8 kartu ulasan dan mengabaikan sortir **Terbaru**.
- Perlu login Google pada jendela browser yang muncul (profil disimpan di `.browser_profile/`).
- Hanya satu proses crawl boleh berjalan; permintaan kedua ditolak dengan `409`.

### Langkah 5 — Jalankan analisis sentimen AI

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe ai_sentiment_pipeline.py
```

Pipeline memanggil 9Router (`cbai/deepseek-v4.1-flash`) dan mengklasifikasikan setiap ulasan ke salah satu dari 6 aspek:

`pelayanan_nakes`, `antrean_bpjs`, `farmasi_obat`, `biaya_administrasi`, `kebersihan_fasilitas`, `lainnya`.

### Langkah 6 — Jalankan scraper service (untuk otomatisasi n8n)

```powershell
.\.venv\Scripts\python.exe scraper_service.py
```

Service berjalan di `http://127.0.0.1:8086`, memvalidasi header `X-Token`, dan memakai lock non-blocking.

Untuk menjalankan permanen di background & autostart:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tahap13_setup_24x7.ps1 -RegisterScraperTask
```

### Langkah 7 — Impor workflow n8n

1. Buka `http://localhost:5678`.
2. **Pertama kali**: n8n meminta pembuatan akun *owner*. Isi email & password, lalu catat nilainya ke `N8N_BASIC_AUTH_USER` dan `N8N_BASIC_AUTH_PASSWORD` di `.env` (dipakai `scripts/update_n8n_workflow_mode.py` untuk login).
3. **Workflows → Import from File** → pilih `workflows/rs_surabaya_sentiment_workflow.json`.
4. Buat **3 credential** berikut (nama harus persis sama):

| Nama Credential | Tipe | Isi |
|---|---|---|
| `Postgres Analytics (postgres:5432)` | Postgres | host `postgres`, port `5432`, db `analytics`, user `n8n`, password = `POSTGRES_PASSWORD` |
| `Scraper Service X-Token` | Header Auth | Name `X-Token`, Value = `SCRAPER_TOKEN` |
| `9Router Bearer Auth` | Header Auth | Name `Authorization`, Value `Bearer <ROUTER_API_KEY>` |

Atau buat otomatis dari `.env`:

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe scripts\setup_n8n_credentials.py
```

5. Aktifkan workflow. Jadwal: **`0 10,22 * * *`** (10:00 & 22:00 WIB, tiap 12 jam).

Alur 7 node: `Jadwal 12 Jam` → `Picu Crawler` → `Ambil Ulasan Belum Dianalisis` → `Ada Ulasan?` → `Analisis 9Router` → `Parse & Validasi` → `Simpan Hasil`.

### Langkah 8 — Export dataset untuk Power BI

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe export_dataset.py
.\.venv\Scripts\python.exe generate_excel.py
```

Menghasilkan:

- `data_export/dataset_hospital_sentiment_detail.csv`
- `data_export/dataset_hospital_summary.csv`
- `data_export/dataset_dashboard.json`
- `data_export/dataset_powerbi_ready.xlsx` ← sumber model Power BI

### Langkah 9 — Buka dashboard Power BI

```powershell
.\.venv\Scripts\python.exe scripts\fix_powerbi_path.py
```

> **Wajib dijalankan sekali setelah clone.** Query M Power BI hanya mendukung *path absolut*, bukan relatif. Skrip ini menulis ulang path Excel di model agar menunjuk ke `data_export/dataset_powerbi_ready.xlsx` di folder repo Anda.

Lalu buka **`Dashboard_RS_Surabaya.pbip`** dengan Power BI Desktop:

1. Jika muncul "Trust this document?", pilih **Yes**.
2. Klik **Refresh** (model `import` membangun ulang dari Excel, ±30–60 detik).
3. **Save**.

**Isi dashboard (3 halaman / 26 visual):**

| Halaman | Isi |
|---|---|
| 1. Ringkasan Eksekutif | 4 KPI (total ulasan, NSS, positif, negatif), donut sentimen, bar NSS per RS, slicer kecamatan/tipe/aspek |
| 2. Akar Masalah | KPI rata-rata rating & jumlah negatif, bar jumlah per aspek, bar skor per aspek, tabel ranking aspek |
| 3. Detail Ulasan | KPI total & rata-rata bintang, slicer RS/sentimen, tabel ulasan lengkap |

### Langkah 10 — Verifikasi end-to-end

```powershell
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe scripts\tahap9_verify_e2e.py
```

Skrip mencetak laporan konsistensi. Yang harus dicek:

| Baris output | Nilai yang benar |
|---|---|
| `dim_hospital` | `21 (target: 21)` |
| `fact_sentiment` | `(cocok raw_posts: True)` |
| `is_analyzed = false` | `0` |
| `model parse_failed` | `0` |
| `label_score_mismatch` | `0` |
| `Distribusi sentimen` | `positif=317, netral=13, negatif=98` |
| `NSS total (manual)` | `+0.5117` |
| `Porsi aspek 'lainnya'` | di bawah 25% |
| `Selisih v_hospital_summary vs raw_posts` | `0` |

---

## 3. Struktur Repo

```
fp_bigdata/
├── docker-compose.yml                  # PostgreSQL 16 + n8n 2.48.5
├── 00-init.sql                         # Membuat database `analytics`
├── schema.sql                          # Tabel + index + 2 view analitik
├── .env.example                        # Template konfigurasi
├── requirements.txt
│
├── scrape_all_real_maps.py             # Crawler Google Maps (Playwright, urut Terbaru)
├── ai_sentiment_pipeline.py            # Klasifikasi sentimen + aspek via 9Router
├── scraper_service.py                  # HTTP service :8086 (X-Token, lock 409)
├── export_dataset.py                   # PostgreSQL → CSV + JSON
├── generate_excel.py                   # CSV → Excel siap Power BI
├── generate_pbip_project.py            # Generator proyek PBIP/TMDL/PBIR
├── env_utils.py                        # Loader .env (stdlib)
│
├── Dashboard_RS_Surabaya.pbip          # Entry point Power BI
├── Dashboard_RS_Surabaya.Report/       # 3 halaman, 26 visual (PBIR)
├── Dashboard_RS_Surabaya.SemanticModel/# Model TMDL (2 tabel + relasi)
│
├── data_export/
│   ├── dataset_powerbi_ready.xlsx      # Sumber data Power BI (2 sheet)
│   ├── dataset_hospital_sentiment_detail.csv   # 428 baris detail ulasan
│   ├── dataset_hospital_summary.csv            # 21 baris ringkasan RS
│   └── dataset_dashboard.json
│
├── workflows/
│   └── rs_surabaya_sentiment_workflow.json     # Workflow n8n 7 node
│
└── scripts/
    ├── fix_powerbi_path.py             # Perbaiki path absolut model Power BI
    ├── setup_n8n_credentials.py        # Buat 3 credential n8n dari .env
    ├── update_n8n_workflow_mode.py     # Ubah mode crawler via n8n API
    ├── verify_newest_reviews.py        # Verifikasi urutan Terbaru
    ├── tahap1_check_env.ps1            # Cek prasyarat lingkungan
    ├── tahap9_verify_e2e.py            # Verifikasi end-to-end
    ├── tahap11_cleanup_backup.ps1      # Backup zip + bersihkan cache
    ├── tahap13_setup_24x7.ps1          # Autostart scraper service
    └── tahap13_blind_eval.py           # Evaluasi akurasi (blind sampling)
```

---

## 4. Skema Database

**Tabel**

- `analytics.dim_hospital` — 21 rumah sakit (nama, tipe, kelas, kecamatan, alamat)
- `analytics.raw_posts` — ulasan mentah + `source_id` SHA-256 deterministik, flag `is_analyzed`
- `analytics.fact_sentiment` — label sentimen, skor, aspek, ringkasan AI (1:1 dengan `raw_posts`)

**View**

- `analytics.v_hospital_sentiment_detail` — join lengkap siap ekspor (14 kolom)
- `analytics.v_hospital_summary` — agregat per RS (total, rata-rata bintang, jumlah & persentase sentimen)

Cek cepat:

```powershell
docker exec big-data-db psql -U n8n -d analytics -c "SELECT * FROM analytics.v_hospital_summary LIMIT 5;"
```

---

## 5. Hasil Analisis

### Distribusi sentimen

| Sentimen | Jumlah | Porsi |
|---|---|---|
| Positif | 317 | 74.1% |
| Netral | 13 | 3.0% |
| Negatif | 98 | 22.9% |

### Skor per aspek (diurutkan dari terburuk)

| Aspek | Ulasan | Skor rata-rata |
|---|---|---|
| `antrean_bpjs` | 22 | **−0.600** |
| `farmasi_obat` | 12 | −0.408 |
| `biaya_administrasi` | 15 | −0.263 |
| `lainnya` | 34 | +0.394 |
| `kebersihan_fasilitas` | 33 | +0.553 |
| `pelayanan_nakes` | 312 | +0.578 |

**Temuan utama:** kualitas layanan tenaga kesehatan sudah sangat baik (+0.578 dari 312 ulasan), tetapi **antrean BPJS** adalah titik terlemah (−0.600) — ini prioritas perbaikan operasional.

---

## 6. Catatan Teknis

**Determinisme & anti-duplikat.** Setiap ulasan diberi `source_id` deterministik `gmaps_<sha256 24 hex>` dari nama RS + pengulas + teks bersih, dengan constraint `UNIQUE (source, source_id)` dan `ON CONFLICT DO NOTHING`. Crawl ulang tidak menggandakan data dan tidak pernah `TRUNCATE`.

**Sortir Terbaru.** Crawler memaksa sortir *Terbaru* dan memverifikasinya (`scripts/verify_newest_reviews.py`). Mode headless tidak dipakai karena Google membatasi daftar ulasan.

**Proteksi prompt.** Teks ulasan dibungkus tag `<ulasan>...</ulasan>` agar instruksi di dalam ulasan tidak bisa membajak prompt LLM.

**Idempoten.** `generate_pbip_project.py` menimpa folder `definition` secara bersih dan memakai UUIDv5 stabil, sehingga regenerasi menghasilkan GUID yang sama.

**Mode import.** Model Power BI memakai `mode: import` dari Excel. Cache `.pbi/cache.abf` sengaja tidak disertakan agar model dibangun ulang dari data yang benar saat pertama dibuka.

**Evaluasi akurasi.** `scripts/tahap13_blind_eval.py` mengekspor sampel acak tanpa label untuk dinilai manual; kunci jawaban disimpan terpisah dan tidak di-commit.

---

## 7. Troubleshooting

| Masalah | Solusi |
|---|---|
| Power BI gagal refresh: *file not found* | Jalankan `.\.venv\Scripts\python.exe scripts\fix_powerbi_path.py` lalu Refresh |
| Power BI minta "Trust document" | Pilih **Yes** — normal untuk file PBIP |
| `docker compose up` gagal: port dipakai | Hentikan PostgreSQL lokal atau ubah port di `docker-compose.yml` |
| Crawler hanya dapat 8 ulasan | Pastikan `--mode headed`, bukan headless |
| Crawler `409` | Masih ada proses crawl lain; tunggu selesai |
| `UnicodeEncodeError` di PowerShell | Set `$env:PYTHONIOENCODING="utf-8"` |
| n8n: credential tidak ditemukan | Buat 3 credential dengan nama **persis** seperti tabel Langkah 7 |
| 9Router connection refused | Pastikan server 9Router hidup di `127.0.0.1:20128` |

---

## 8. Keamanan

Repo ini **tidak** memuat rahasia apa pun:

- `.env` — diblokir `.gitignore`, hanya `.env.example` yang disertakan.
- `.browser_profile/` — sesi login Google, tidak di-commit.
- `data_export/eval/blind_sample_key_PRIVATE.csv` — kunci evaluasi, tidak di-commit.
- Cache & setelan lokal Power BI (`.pbi/`) — tidak di-commit.

Data ulasan memuat nama tampilan pengulas publik sebagaimana tertulis di Google Maps.
