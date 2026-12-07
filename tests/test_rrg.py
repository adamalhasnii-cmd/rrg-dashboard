"""Unit test untuk perhitungan RRG di rrg.py."""

import numpy as np
import pandas as pd

from rrg import classify_quadrant, compute_asset_rrg


def _make_index(n: int) -> pd.DatetimeIndex:
    return pd.date_range("2026-01-01", periods=n, freq="1D", tz="Asia/Jakarta")


def test_constant_asset_vs_benchmark_near_100():
    """Aset yang konstan terhadap benchmark menghasilkan RS-Ratio dan RS-Momentum = 100."""
    n_bars = 80
    idx = _make_index(n_bars)
    benchmark = pd.Series(np.linspace(100.0, 120.0, n_bars), index=idx)
    # Aset selalu 2x benchmark -> RS konstan = 2.0
    asset = benchmark * 2.0

    res = compute_asset_rrg(asset, benchmark, n_window=20, m_roc=5, trail_length=20)
    assert res["sufficient"] is True
    assert len(res["trail"]) == 20
    latest = res["latest"]
    assert abs(latest["rs_ratio"] - 100.0) < 1e-6
    assert abs(latest["rs_momentum"] - 100.0) < 1e-6


def test_rising_asset_ends_in_leading():
    """Aset yang naik stabil dengan akselerasi terhadap benchmark berakhir di kuadran Leading."""
    n_bars = 90
    idx = _make_index(n_bars)
    benchmark = pd.Series(np.full(n_bars, 100.0), index=idx)

    # Awal datar, lalu naik dengan akselerasi sehingga RS-Ratio > 100 dan RS-Momentum > 100
    t = np.arange(n_bars, dtype=float)
    rs_vals = np.where(t < 30, 100.0, 100.0 + 0.08 * (np.maximum(t - 29.0, 0.0) ** 2.2))
    asset = pd.Series(rs_vals, index=idx)

    res = compute_asset_rrg(asset, benchmark, n_window=20, m_roc=5, trail_length=20)
    assert res["sufficient"] is True
    latest = res["latest"]
    assert latest["rs_ratio"] > 100.0
    assert latest["rs_momentum"] > 100.0
    assert latest["quadrant"] == "Leading"


def test_insufficient_data_marks_not_enough_without_crash():
    """Data kurang dari N + M + N + trail (65 bar) ditandai 'data tidak cukup' tanpa crash."""
    n_bars = 50
    idx = _make_index(n_bars)
    benchmark = pd.Series(np.linspace(100.0, 110.0, n_bars), index=idx)
    asset = pd.Series(np.linspace(50.0, 60.0, n_bars), index=idx)

    res = compute_asset_rrg(asset, benchmark, n_window=20, m_roc=5, trail_length=20)
    assert res["sufficient"] is False
    assert res["status"] == "data tidak cukup"
    assert res["trail"] == []
    assert res["latest"] is None


def test_zero_division_and_nan_handling():
    """Benchmark bernilai 0 atau NaN di awal tidak menyebabkan inf/exception."""
    n_bars = 80
    idx = _make_index(n_bars)
    benchmark = pd.Series(np.full(n_bars, 100.0), index=idx)
    benchmark.iloc[0] = 0.0
    benchmark.iloc[1] = np.nan
    asset = pd.Series(np.linspace(100.0, 130.0, n_bars), index=idx)

    res = compute_asset_rrg(asset, benchmark, n_window=20, m_roc=5, trail_length=20)
    assert res["sufficient"] is True
    for pt in res["trail"]:
        assert np.isfinite(pt["rs_ratio"])
        assert np.isfinite(pt["rs_momentum"])


def test_classify_quadrant():
    assert classify_quadrant(101.0, 101.0) == "Leading"
    assert classify_quadrant(101.0, 99.0) == "Weakening"
    assert classify_quadrant(99.0, 99.0) == "Lagging"
    assert classify_quadrant(99.0, 101.0) == "Improving"
