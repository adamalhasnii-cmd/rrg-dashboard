"""Unit test untuk data.py menggunakan data dummy (tanpa koneksi jaringan)."""

from datetime import datetime, timezone
from unittest.mock import patch

import numpy as np
import pandas as pd

import config
import data
from rrg import compute_asset_rrg


def _make_df(timestamps_utc: list[str], values: list[float]) -> pd.DataFrame:
    idx = pd.to_datetime(timestamps_utc, utc=True)
    return pd.DataFrame({"close": values}, index=idx)


def test_different_benchmarks_produce_different_rs():
    """Benchmark berbeda menghasilkan RS berbeda untuk aset yang sama."""
    idx = pd.date_range("2026-01-01", periods=80, freq="1D", tz="UTC")
    asset = pd.Series(np.linspace(100.0, 140.0, 80), index=idx)
    bm_a = pd.Series(np.full(80, 100.0), index=idx)
    bm_b = pd.Series(np.linspace(100.0, 200.0, 80), index=idx)

    res_a = compute_asset_rrg(asset, bm_a)
    res_b = compute_asset_rrg(asset, bm_b)
    assert res_a["sufficient"] and res_b["sufficient"]
    assert res_a["latest"]["rs"] != res_b["latest"]["rs"]
    assert res_a["latest"]["rs_ratio"] != res_b["latest"]["rs_ratio"]


def test_asset_matching_active_benchmark_is_skipped():
    """Aset yang tickernya sama dengan benchmark aktif otomatis dilewati."""
    idx = pd.date_range("2026-01-01", periods=70, freq="1D", tz="UTC")
    dummy_df = pd.DataFrame({"close": np.linspace(100.0, 120.0, 70)}, index=idx)

    # Tambahkan aset dummy berticker SPY ke config sementara, lalu uji dengan benchmark SPY
    fake_assets = [
        {
            "id": "spy_dup",
            "label": "SPY Duplicate",
            "type": "single",
            "source": "yfinance",
            "tickers": ["SPY"],
            "is_yield": False,
            "note": None,
        },
        {
            "id": "gold",
            "label": "Gold",
            "type": "single",
            "source": "yfinance",
            "tickers": ["GC=F"],
            "is_yield": False,
            "note": None,
        },
    ]

    with (
        patch.object(config, "ASSET_CLASSES", fake_assets),
        patch.object(config, "DROP_INCOMPLETE_BAR", False),
        patch("data.fetch_benchmark_series", return_value=(dummy_df, "SPY", False)),
        patch("data.fetch_series_with_cache", return_value=(dummy_df, False)),
    ):
        res = data.load_combination_data("SPY", "1D")

    assert "spy_dup" not in res["asset_meta"]
    assert "gold" in res["asset_meta"]
    assert res["loaded_assets"] == 1
    assert res["total_assets"] == 1


def test_merge_asof_1h_preserves_30_minute_grid():
    """merge_asof pada grid bar :30 tidak menggeser atau menghilangkan bar."""
    bm_idx = pd.to_datetime(
        ["2026-12-04 14:30:00+00:00", "2026-12-04 15:30:00+00:00", "2026-12-04 16:30:00+00:00"],
        utc=True,
    )
    asset_df = _make_df(
        ["2026-12-04 14:00:00+00:00", "2026-12-04 15:00:00+00:00", "2026-12-04 16:00:00+00:00"],
        [10.0, 20.0, 30.0],
    )

    aligned, is_stale = data._align_single_series(asset_df, bm_idx, "1H")
    assert list(aligned.index) == list(bm_idx)
    assert aligned.tolist() == [10.0, 20.0, 30.0]
    assert is_stale is False


def test_drop_incomplete_bar_1h_1d_1w():
    """drop_incomplete_benchmark_bar membuang bar terakhir yang belum selesai untuk 1H, 1D, 1W."""
    # 1H: bar terakhir open 10:00 UTC, sekarang 10:30 UTC -> belum selesai -> dibuang
    df_1h = _make_df(["2026-12-07 09:00:00+00:00", "2026-12-07 10:00:00+00:00"], [100.0, 101.0])
    now_1h = datetime(2026, 12, 7, 10, 30, tzinfo=timezone.utc)
    out_1h = data.drop_incomplete_benchmark_bar(df_1h, "1H", "fx", now_utc=now_1h)
    assert len(out_1h) == 1
    assert out_1h.index[-1] == pd.Timestamp("2026-12-07 09:00:00+00:00")

    # 1D (SPY): bar 2026-12-07 (05:00 UTC = 00:00 ET), sekarang 15:00 ET (20:00 UTC) < 16:00 ET -> dibuang
    df_1d = _make_df(["2026-12-04 05:00:00+00:00", "2026-12-07 05:00:00+00:00"], [700.0, 705.0])
    now_1d_before_close = datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc)  # 15:00 EST
    out_1d = data.drop_incomplete_benchmark_bar(df_1d, "1D", "us_equity", now_utc=now_1d_before_close)
    assert len(out_1d) == 1

    # 1D (SPY): setelah 16:00 ET (21:05 UTC) -> bar 2026-12-07 dipertahankan
    now_1d_after_close = datetime(2026, 12, 7, 21, 5, tzinfo=timezone.utc)
    out_1d_kept = data.drop_incomplete_benchmark_bar(df_1d, "1D", "us_equity", now_utc=now_1d_after_close)
    assert len(out_1d_kept) == 2

    # 1W (DXY): bar minggu Senin 2026-12-07, sekarang Rabu 2026-12-09 -> belum Jumat 17:00 ET -> dibuang
    df_1w = _make_df(["2026-11-30 05:00:00+00:00", "2026-12-07 05:00:00+00:00"], [104.0, 104.5])
    now_1w_midweek = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    out_1w = data.drop_incomplete_benchmark_bar(df_1w, "1W", "fx", now_utc=now_1w_midweek)
    assert len(out_1w) == 1
    assert out_1w.index[-1] == pd.Timestamp("2026-11-30 05:00:00+00:00")
