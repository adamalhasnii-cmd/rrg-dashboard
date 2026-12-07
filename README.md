# Dashboard Relative Rotation Graph (RRG) Gaya JdK

Dashboard **Relative Rotation Graph (RRG)** gaya JdK berbasis Python yang mengambil data gratis (tanpa API key berbayar/akun) dan menghasilkan **satu file HTML statis interaktif** (`rrg_dashboard.html`) dengan Plotly tertanam (*offline-ready*).

---

## Fitur Utama
- **6 Kombinasi Pre-computed**: Toggle instan tanpa reload untuk **Benchmark** (`DXY` default | `SPY`) dan **Timeframe** (`1H` | `1D` | `1W`).
- **Sumber Data Gratis**:
  - `yfinance`: `DX-Y.NYB` (fallback otomatis ke `DX=F` jika kelengkapan < 90%), `SPY`, `GC=F` (Gold), `CL=F` (Oil WTI), `^TNX` (US 10Y Yield), serta basket US Stocks (`QQQ`, `DIA`, `IWM`).
  - Binance Public API (`data-api.binance.vision/api/v3/klines`, tanpa API key): basket Crypto (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`).
- **Cache Incremental Parquet**: Disimpan terpisah per timeframe dan per ticker di `data/1h/`, `data/1d/`, `data/1w/`. Jika fetch gagal atau bar aset melewati batas toleransi penyejajaran, dashboard otomatis fallback ke cache dan menampilkan banner **"data stale"**.
- **Alignment Ketat**:
  - `1H` disejajarkan ke grid benchmark menggunakan `merge_asof(..., direction="backward", tolerance=4d)` tanpa resample ke jam bulat (menjaga bar `:30` pada `SPY`).
  - `1D` & `1W` disejajarkan berdasarkan tanggal/awal minggu (Senin) dengan batas `ffill` (`5` bar untuk `1D`, `2` bar untuk `1W`).
  - Bar terakhir yang periodenya belum selesai otomatis dibuang (`DROP_INCOMPLETE_BAR = True`).

---

## Cara Menjalankan

```bash
# 1. Aktifkan virtual environment
source .venv/bin/activate

# 2. (Opsional) Instal dependensi jika belum
pip install -r requirements.txt

# 3. Jalankan unit test
pytest -v

# 4. Generate dashboard HTML statis
python app.py
```

Setelah `python app.py` selesai, buka file `rrg_dashboard.html` langsung di browser desktop maupun mobile (tidak memerlukan server).

---

## Cara Menambah Benchmark atau Timeframe

Semua konfigurasi terpusat di [`config.py`](config.py):

1. **Menambah Benchmark Baru**:
   Tambahkan entri baru pada dictionary `BENCHMARKS`:
   ```python
   "IHSG": {
       "id": "IHSG",
       "label": "IHSG (^JKSE)",
       "ticker": "^JKSE",
       "fallback_ticker": None,
       "market_type": "idx",  # tambahkan logika jam bursa IDX di data.py:get_market_status
   }
   ```
   Aset atau komponen basket yang ticker-nya sama dengan benchmark aktif akan otomatis dilewati.

2. **Menambah atau Mengubah Timeframe**:
   Tambahkan/edit entri pada dictionary `TIMEFRAMES` (termasuk `lookback_days`, `n_window`, `m_roc`, dan `trail_length`).

---

## Auto-refresh dengan Cron

File `rrg_dashboard.html` menyertakan `<meta http-equiv="refresh" content="1800">` (diatur lewat `REFRESH_SECONDS` di `config.py`) sehingga browser akan memuat ulang halaman secara otomatis setiap 30 menit.

> **Catatan:** Indikator hitung mundur *"Reload dalam mm:ss"* di header hanya menunjukkan kapan browser memuat ulang file HTML; data baru hanya akan muncul apabila `app.py` dijalankan ulang (lewat cron atau secara manual). Untuk memperbarui data di belakang layar secara berkala (misalnya setiap 30 menit) lewat cron:

```bash
crontab -e
```

Tambahkan baris berikut (sesuaikan path direktori proyek Anda):

```cron
*/30 * * * * cd /path/ke/RRG && .venv/bin/python app.py >> rrg_cron.log 2>&1
```

---

## Catatan Interpretasi

- **Volatilitas Rendah pada DXY**: Indeks Dolar AS (`DXY`) memiliki volatilitas harian/mingguan yang jauh lebih rendah dibanding aset berisiko seperti kripto, saham, atau komoditas. Akibatnya, saat memakai `DXY` sebagai benchmark, perubahan `RS-Ratio` terutama mencerminkan **performa absolut aset tersebut dibandingkan kekuatan/kelemahan dolar AS**, bukan rotasi relatif antar-aset berisiko yang bervolatilitas sebanding.
- **US 10Y Yield (`^TNX`)**: Dihitung dari **level yield (%)**, bukan harga obligasi. Kenaikan `RS` berarti imbal hasil naik relatif terhadap benchmark (bukan harga naik).
- **Cara Membaca RRG**:
  - `RS-Ratio > 100`: Aset mengalahkan (*outperform*) benchmark.
  - `RS-Momentum > 100`: Keunggulan relatif sedang membesar (laju `RS-Ratio` meningkat).
  - Rotasi umumnya bergerak **searah jarum jam**: `Improving` → `Leading` → `Weakening` → `Lagging`.
