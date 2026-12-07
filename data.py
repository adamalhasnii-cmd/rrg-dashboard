"""Pengambilan data gratis (yfinance & Binance public API), cache parquet per timeframe, dan alignment."""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf

import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("rrg.data")

WIB_TZ = ZoneInfo(config.DISPLAY_TIMEZONE)
NY_TZ = ZoneInfo("America/New_York")

# Memo in-memory per (ticker, timeframe_id) selama satu kali run
_FETCH_MEMO: dict[tuple[str, str], tuple[pd.DataFrame | None, bool]] = {}


def clear_fetch_memo() -> None:
    """Bersihkan memo in-memory hasil fetch."""
    _FETCH_MEMO.clear()


def _safe_filename(ticker: str) -> str:
    """Ubah simbol ticker menjadi nama file parquet yang aman."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", ticker)


def _cache_path(ticker: str, tf_cfg: dict[str, Any]) -> Path:
    """Path file cache parquet terpisah per timeframe dan per ticker."""
    subdir = config.DATA_DIR / tf_cfg["cache_subdir"]
    subdir.mkdir(parents=True, exist_ok=True)
    return subdir / f"{_safe_filename(ticker)}.parquet"


def _read_cache(path: Path) -> pd.DataFrame | None:
    """Baca cache parquet jika ada dan valid."""
    if not path.exists():
        return None
    try:
        df = pd.read_parquet(path)
        if df.empty or "close" not in df.columns:
            return None
        df.index = pd.to_datetime(df.index, utc=True)
        df.index.name = "timestamp"
        df = df[["close"]].dropna().sort_index()
        df = df[~df.index.duplicated(keep="last")]
        return df
    except Exception as exc:
        logger.warning("Gagal membaca cache %s: %s", path, exc)
        return None


def _write_cache(path: Path, df: pd.DataFrame) -> None:
    """Simpan seri harga ke cache parquet."""
    if df is None or df.empty:
        return
    clean = df[["close"]].dropna().sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]
    clean.index = pd.to_datetime(clean.index, utc=True)
    clean.index.name = "timestamp"
    clean.to_parquet(path, engine="pyarrow")


def _with_retry(fn, description: str):
    """Jalankan fungsi dengan retry dan exponential backoff."""
    last_exc = None
    for attempt in range(config.MAX_RETRIES):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < config.MAX_RETRIES - 1:
                delay = config.RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    "Percobaan %d/%d gagal untuk %s: %s. Retry dalam %.1fs...",
                    attempt + 1,
                    config.MAX_RETRIES,
                    description,
                    exc,
                    delay,
                )
                time.sleep(delay)
    raise RuntimeError(f"Gagal mengambil {description} setelah {config.MAX_RETRIES} percobaan: {last_exc}")


def _fetch_yfinance(ticker: str, interval: str, start_dt: datetime, end_dt: datetime) -> pd.DataFrame:
    """Ambil data harga Close dari yfinance dalam rentang waktu UTC."""
    def _call():
        tkr = yf.Ticker(ticker)
        hist = tkr.history(
            start=start_dt.strftime("%Y-%m-%d"),
            end=(end_dt + timedelta(days=1)).strftime("%Y-%m-%d"),
            interval=interval,
            auto_adjust=False,
        )
        if hist is None or hist.empty:
            raise ValueError(f"Data kosong dari yfinance untuk {ticker} ({interval})")
        if "Close" not in hist.columns:
            raise ValueError(f"Kolom Close tidak ditemukan untuk {ticker}")
        out = hist[["Close"]].rename(columns={"Close": "close"}).dropna()
        idx = pd.to_datetime(out.index)
        if idx.tz is None:
            idx = idx.tz_localize("UTC")
        else:
            idx = idx.tz_convert("UTC")
        out.index = idx
        out.index.name = "timestamp"
        out["close"] = out["close"].astype(float)
        return out[~out.index.duplicated(keep="last")].sort_index()

    return _with_retry(_call, f"yfinance:{ticker} ({interval})")


def _fetch_binance(symbol: str, interval: str, start_dt: datetime, end_dt: datetime) -> pd.DataFrame:
    """Ambil data harga Close dari Binance public API (/api/v3/klines) tanpa API key."""
    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = int(end_dt.timestamp() * 1000)
    rows: list[tuple[int, float]] = []
    cursor = start_ms

    while cursor < end_ms:
        def _call(cur=cursor):
            resp = requests.get(
                config.BINANCE_KLINES_URL,
                params={
                    "symbol": symbol,
                    "interval": interval,
                    "startTime": cur,
                    "endTime": end_ms,
                    "limit": 1000,
                },
                timeout=15,
            )
            resp.raise_for_status()
            return resp.json()

        data = _with_retry(_call, f"binance:{symbol} ({interval})")
        if not data:
            break
        for kline in data:
            open_time_ms = int(kline[0])
            close_price = float(kline[4])
            rows.append((open_time_ms, close_price))
        last_open_ms = int(data[-1][0])
        if last_open_ms <= cursor or len(data) < 1000:
            break
        cursor = last_open_ms + 1

    if not rows:
        raise ValueError(f"Data kosong dari Binance untuk {symbol} ({interval})")

    df = pd.DataFrame(rows, columns=["open_time_ms", "close"])
    df["timestamp"] = pd.to_datetime(df["open_time_ms"], unit="ms", utc=True)
    df = df.set_index("timestamp")[["close"]].sort_index()
    df = df[~df.index.duplicated(keep="last")]
    return df


def fetch_series_with_cache(
    ticker: str,
    source: str,
    tf_cfg: dict[str, Any],
) -> tuple[pd.DataFrame | None, bool]:
    """Ambil seri harga dengan incremental cache parquet dan fallback ke cache bila gagal.

    Menggunakan memo in-memory per (ticker, timeframe_id) selama satu kali run.

    Returns:
        (dataframe_atau_None, is_stale)
    """
    memo_key = (ticker, tf_cfg["id"])
    if memo_key in _FETCH_MEMO:
        df_memo, stale_memo = _FETCH_MEMO[memo_key]
        return (df_memo.copy() if df_memo is not None else None), stale_memo

    cache_file = _cache_path(ticker, tf_cfg)
    cached_df = _read_cache(cache_file)

    now_utc = datetime.now(timezone.utc)
    lookback_start = now_utc - timedelta(days=tf_cfg["lookback_days"])

    if cached_df is not None and not cached_df.empty:
        # Ambil data baru dengan overlap 3 hari untuk memastikan bar terakhir ter-update
        last_ts = cached_df.index.max().to_pydatetime()
        fetch_start = max(lookback_start, last_ts - timedelta(days=3))
    else:
        fetch_start = lookback_start

    try:
        if source == "yfinance":
            new_df = _fetch_yfinance(ticker, tf_cfg["yf_interval"], fetch_start, now_utc)
        elif source == "binance":
            new_df = _fetch_binance(ticker, tf_cfg["binance_interval"], fetch_start, now_utc)
        else:
            raise ValueError(f"Sumber data tidak dikenal: {source}")

        if cached_df is not None and not cached_df.empty:
            combined = pd.concat([cached_df, new_df])
            combined = combined[~combined.index.duplicated(keep="last")].sort_index()
        else:
            combined = new_df

        # Potong sesuai lookback window agar ukuran cache tetap relevan
        cutoff = pd.Timestamp(lookback_start)
        combined = combined[combined.index >= cutoff]
        _write_cache(cache_file, combined)
        _FETCH_MEMO[memo_key] = (combined, False)
        return combined.copy(), False

    except Exception as exc:
        logger.warning("Fetch gagal untuk %s (%s): %s", ticker, tf_cfg["id"], exc)
        if cached_df is not None and not cached_df.empty:
            logger.warning("Menggunakan cache (stale) untuk %s (%s)", ticker, tf_cfg["id"])
            cutoff = pd.Timestamp(lookback_start)
            sliced = cached_df[cached_df.index >= cutoff]
            _FETCH_MEMO[memo_key] = (sliced, True)
            return sliced.copy(), True
        _FETCH_MEMO[memo_key] = (None, False)
        return None, False


def fetch_benchmark_series(
    bm_cfg: dict[str, Any],
    tf_cfg: dict[str, Any],
) -> tuple[pd.DataFrame | None, str, bool]:
    """Ambil seri benchmark. Satu seri hanya berasal dari satu ticker (tidak disambung).

    Jika ticker utama kosong atau jumlah bar < 90% dari yang diharapkan, fallback ke fallback_ticker.
    Returns:
        (df, active_ticker_used, is_stale)
    """
    primary_ticker = bm_cfg["ticker"]
    fallback_ticker = bm_cfg.get("fallback_ticker")
    market_type = bm_cfg["market_type"]
    expected = tf_cfg["expected_bars"].get(market_type, 100)
    min_required = int(expected * config.BENCHMARK_MIN_COMPLETENESS)

    df_primary, stale_primary = fetch_series_with_cache(primary_ticker, "yfinance", tf_cfg)
    actual_count = len(df_primary) if df_primary is not None else 0

    if df_primary is not None and actual_count >= min_required:
        return df_primary, primary_ticker, stale_primary

    if fallback_ticker:
        logger.warning(
            "[%s | %s] Benchmark %s tidak lengkap (%d/%d bar, <90%% dari ekspektasi %d). Fallback otomatis ke %s.",
            bm_cfg["id"],
            tf_cfg["id"],
            primary_ticker,
            actual_count,
            min_required,
            expected,
            fallback_ticker,
        )
        df_fb, stale_fb = fetch_series_with_cache(fallback_ticker, "yfinance", tf_cfg)
        if df_fb is not None and not df_fb.empty:
            return df_fb, fallback_ticker, stale_fb

    return df_primary, primary_ticker, stale_primary


def drop_incomplete_benchmark_bar(
    bm_df: pd.DataFrame,
    tf_id: str,
    market_type: str,
    now_utc: datetime | None = None,
) -> pd.DataFrame:
    """Buang bar terakhir benchmark jika periode bar tersebut belum selesai."""
    if not config.DROP_INCOMPLETE_BAR or bm_df is None or bm_df.empty:
        return bm_df

    if now_utc is None:
        now_utc = datetime.now(timezone.utc)

    df = bm_df[~bm_df.index.duplicated(keep="last")].sort_index()
    last_ts_utc = df.index[-1].to_pydatetime()
    close_hour = 16 if market_type == "us_equity" else 17

    if tf_id == "1H":
        if last_ts_utc + timedelta(hours=1) > now_utc:
            return df.iloc[:-1]
        return df

    last_ny = last_ts_utc.astimezone(NY_TZ)
    if tf_id == "1D":
        bar_date = last_ny.date()
        close_ny = datetime(bar_date.year, bar_date.month, bar_date.day, close_hour, 0, tzinfo=NY_TZ)
        if now_utc < close_ny.astimezone(timezone.utc):
            return df.iloc[:-1]
        return df

    if tf_id == "1W":
        monday_date = last_ny.date() - timedelta(days=last_ny.weekday())
        friday_date = monday_date + timedelta(days=4)
        close_ny = datetime(friday_date.year, friday_date.month, friday_date.day, close_hour, 0, tzinfo=NY_TZ)
        if now_utc < close_ny.astimezone(timezone.utc):
            return df.iloc[:-1]
        return df

    return df


def _align_single_series(
    asset_df: pd.DataFrame,
    benchmark_index: pd.DatetimeIndex,
    tf_id: str,
) -> tuple[pd.Series, bool]:
    """Sejajarkan satu seri harga aset ke timestamp grid benchmark aktif dengan batas toleransi.

    Returns:
        (aligned_series, is_stale_due_to_limit)
    """
    if tf_id == "1H":
        # Jangan resample ke jam bulat: gunakan merge_asof backward (toleransi 4 hari)
        grid_df = pd.DataFrame({"ts": pd.to_datetime(benchmark_index, utc=True).astype("datetime64[ns, UTC]")}).sort_values("ts")
        src_df = (
            asset_df[["close"]]
            .rename_axis("ts")
            .reset_index()
        )
        src_df["ts"] = pd.to_datetime(src_df["ts"], utc=True).astype("datetime64[ns, UTC]")
        src_df = src_df.sort_values("ts")
        merged = pd.merge_asof(
            grid_df,
            src_df,
            on="ts",
            direction="backward",
            tolerance=pd.Timedelta(days=4),
        )
        aligned = pd.Series(merged["close"].to_numpy(), index=benchmark_index, dtype=float)
        is_stale = bool(aligned.notna().any() and pd.isna(aligned.iloc[-1]))
        return aligned, is_stale

    # Untuk 1D dan 1W: sejajarkan berdasarkan tanggal (untuk 1W dinormalisasi ke hari Senin)
    def _to_period_key(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
        dates = idx.tz_convert("UTC").normalize()
        if tf_id == "1W":
            dates = dates - pd.to_timedelta(dates.day_of_week, unit="D")
        return dates

    bm_keys = _to_period_key(benchmark_index)
    asset_keys = _to_period_key(asset_df.index)

    src_series = pd.Series(asset_df["close"].to_numpy(), index=asset_keys, dtype=float)
    src_series = src_series[~src_series.index.duplicated(keep="last")].sort_index()

    ffill_limit = 5 if tf_id == "1D" else 2
    union_keys = src_series.index.union(bm_keys).sort_values()
    aligned_vals = src_series.reindex(union_keys).ffill(limit=ffill_limit).reindex(bm_keys).to_numpy()
    aligned = pd.Series(aligned_vals, index=benchmark_index, dtype=float)
    is_stale = bool(aligned.notna().any() and pd.isna(aligned.iloc[-1]))
    return aligned, is_stale


def _build_basket_series(
    component_dfs: list[pd.DataFrame],
    benchmark_index: pd.DatetimeIndex,
    tf_id: str,
) -> tuple[pd.Series, bool]:
    """Bentuk indeks kumulatif basis 100 dari rata-rata return per bar komponen yang sudah sejajar."""
    aligned_cols = []
    any_stale = False
    for df in component_dfs:
        col, col_stale = _align_single_series(df, benchmark_index, tf_id)
        aligned_cols.append(col)
        if col_stale:
            any_stale = True

    aligned_df = pd.concat(aligned_cols, axis=1)
    returns_df = aligned_df.pct_change(fill_method=None)
    mean_ret = returns_df.mean(axis=1, skipna=True)

    # Bar pertama sebelum ada return valid tetap diberi basis 100 jika komponen tersedia
    valid_mask = aligned_df.notna().any(axis=1)
    idx_series = pd.Series(np.nan, index=benchmark_index, dtype=float)
    if not valid_mask.any():
        return idx_series, any_stale

    first_valid_pos = int(np.argmax(valid_mask.to_numpy()))
    sub_ret = mean_ret.iloc[first_valid_pos:].fillna(0.0)
    cum_idx = 100.0 * (1.0 + sub_ret).cumprod()
    idx_series.iloc[first_valid_pos:] = cum_idx.to_numpy()
    if pd.isna(aligned_df.iloc[-1]).all():
        any_stale = True
    return idx_series, any_stale


def get_market_status(benchmark_id: str, now_utc: datetime | None = None) -> str:
    """Tentukan status pasar (OPEN / CLOSED) berdasarkan benchmark aktif."""
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    bm_cfg = config.BENCHMARKS[benchmark_id]
    market_type = bm_cfg["market_type"]

    if market_type == "us_equity":
        now_ny = now_utc.astimezone(NY_TZ)
        if now_ny.weekday() >= 5:
            return "CLOSED"
        minutes = now_ny.hour * 60 + now_ny.minute
        return "OPEN" if (9 * 60 + 30) <= minutes < (16 * 60) else "CLOSED"

    if market_type == "fx":
        now_ny = now_utc.astimezone(NY_TZ)
        wd = now_ny.weekday()  # 0=Senin .. 6=Minggu
        # Pasar FX buka Minggu 17:00 ET hingga Jumat 17:00 ET
        if wd in (0, 1, 2, 3):
            return "OPEN"
        if wd == 4:
            return "OPEN" if now_ny.hour < 17 else "CLOSED"
        if wd == 6:
            return "OPEN" if now_ny.hour >= 17 else "CLOSED"
        return "CLOSED"

    return "CLOSED"


def load_combination_data(benchmark_id: str, tf_id: str) -> dict[str, Any]:
    """Muat dan sejajarkan data benchmark dan seluruh kelas aset untuk satu kombinasi (benchmark x timeframe)."""
    bm_cfg = config.BENCHMARKS[benchmark_id]
    tf_cfg = config.TIMEFRAMES[tf_id]
    min_required_bars = 2 * tf_cfg["n_window"] + tf_cfg["m_roc"] + tf_cfg["trail_length"]

    bm_df, active_bm_ticker, bm_stale = fetch_benchmark_series(bm_cfg, tf_cfg)
    if bm_df is not None and not bm_df.empty:
        bm_df = drop_incomplete_benchmark_bar(bm_df, tf_id, bm_cfg["market_type"])
        bm_df = bm_df[~bm_df.index.duplicated(keep="last")].sort_index()

    if bm_df is None or bm_df.empty:
        return {
            "benchmark_id": benchmark_id,
            "benchmark_ticker": active_bm_ticker,
            "timeframe_id": tf_id,
            "status": "error",
            "sufficient": False,
            "min_bars": min_required_bars,
            "bar_count": 0,
            "data_as_of": "-",
            "stale": bm_stale,
            "loaded_assets": 0,
            "total_assets": len(config.ASSET_CLASSES),
            "aligned_df": pd.DataFrame(),
            "asset_meta": {},
        }

    bm_index_utc = bm_df.index
    aligned_data: dict[str, pd.Series] = {
        "benchmark": pd.Series(bm_df["close"].to_numpy(), index=bm_index_utc, dtype=float)
    }
    asset_meta: dict[str, dict[str, Any]] = {}
    any_stale = bm_stale
    eligible_total = 0
    loaded_count = 0

    for asset_cfg in config.ASSET_CLASSES:
        tickers = [t for t in asset_cfg["tickers"] if t != active_bm_ticker and t != bm_cfg["ticker"]]
        if not tickers:
            logger.info("[%s | %s] Melewati aset %s karena sama dengan benchmark.", benchmark_id, tf_id, asset_cfg["label"])
            continue

        eligible_total += 1
        comp_dfs: list[pd.DataFrame] = []
        asset_stale = False

        for tkr in tickers:
            df_tkr, tkr_stale = fetch_series_with_cache(tkr, asset_cfg["source"], tf_cfg)
            if tkr_stale:
                asset_stale = True
            if df_tkr is not None and not df_tkr.empty:
                comp_dfs.append(df_tkr)

        if asset_cfg["type"] == "single":
            if not comp_dfs:
                continue
            series, align_stale = _align_single_series(comp_dfs[0], bm_index_utc, tf_id)
        else:
            if not comp_dfs:
                continue
            series, align_stale = _build_basket_series(comp_dfs, bm_index_utc, tf_id)

        if align_stale:
            asset_stale = True

        if series.dropna().empty:
            continue

        aligned_data[asset_cfg["id"]] = series
        loaded_count += 1
        if asset_stale:
            any_stale = True
        asset_meta[asset_cfg["id"]] = {
            "id": asset_cfg["id"],
            "label": asset_cfg["label"],
            "is_yield": asset_cfg["is_yield"],
            "note": asset_cfg["note"],
            "stale": asset_stale,
        }

    aligned_df = pd.DataFrame(aligned_data, index=bm_index_utc)
    # Konversi index ke Asia/Jakarta untuk tampilan & konsistensi output
    aligned_df.index = aligned_df.index.tz_convert(WIB_TZ)
    aligned_df.index.name = "timestamp_wib"

    bar_count = len(aligned_df)
    sufficient = bar_count >= min_required_bars
    data_as_of = (
        aligned_df.index.max().strftime("%Y-%m-%d %H:%M WIB")
        if not aligned_df.empty
        else "-"
    )

    return {
        "benchmark_id": benchmark_id,
        "benchmark_ticker": active_bm_ticker,
        "timeframe_id": tf_id,
        "status": "ok" if sufficient else "data tidak cukup",
        "sufficient": sufficient,
        "min_bars": min_required_bars,
        "bar_count": bar_count,
        "data_as_of": data_as_of,
        "stale": any_stale,
        "loaded_assets": loaded_count,
        "total_assets": eligible_total,
        "aligned_df": aligned_df,
        "asset_meta": asset_meta,
    }


def load_all_combinations() -> dict[tuple[str, str], dict[str, Any]]:
    """Muat data untuk seluruh kombinasi (benchmark x timeframe)."""
    results: dict[tuple[str, str], dict[str, Any]] = {}
    for bm_id in config.BENCHMARKS:
        for tf_id in config.TIMEFRAMES:
            results[(bm_id, tf_id)] = load_combination_data(bm_id, tf_id)
    return results


if __name__ == "__main__":
    print("=== VERIFIKASI TAHAP 1: DATA + CACHE + ALIGNMENT ===")
    all_data = load_all_combinations()
    for (bm_id, tf_id), info in all_data.items():
        df = info["aligned_df"]
        if not df.empty:
            start_wib = df.index.min().strftime("%Y-%m-%d %H:%M WIB")
            end_wib = df.index.max().strftime("%Y-%m-%d %H:%M WIB")
        else:
            start_wib = "-"
            end_wib = "-"
        flag = "CUKUP" if info["sufficient"] else "data tidak cukup"
        print(
            f"\n[{bm_id} x {tf_id}] ticker={info['benchmark_ticker']} | "
            f"bar={info['bar_count']} (min {info['min_bars']}) -> {flag} | "
            f"aset={info['loaded_assets']}/{info['total_assets']} | stale={info['stale']}"
        )
        print(f"  Rentang WIB: {start_wib} s/d {end_wib}")
        if not df.empty:
            print("  3 baris terakhir:")
            print(df.tail(3).round(2).to_string())
