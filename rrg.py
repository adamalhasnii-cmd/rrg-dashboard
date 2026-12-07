"""Perhitungan Relative Rotation Graph (RRG) gaya JdK."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

import config


def classify_quadrant(ratio: float, momentum: float) -> str:
    """Klasifikasikan posisi ke dalam 4 kuadran RRG."""
    if ratio >= 100.0 and momentum >= 100.0:
        return "Leading"
    if ratio >= 100.0 and momentum < 100.0:
        return "Weakening"
    if ratio < 100.0 and momentum < 100.0:
        return "Lagging"
    return "Improving"


def _rolling_zscore_100(series: pd.Series, window: int) -> pd.Series:
    """Hitung 100 + (x - SMA(x, N)) / STD(x, N) dengan penanganan pembagian nol."""
    sma = series.rolling(window=window, min_periods=window).mean()
    std = series.rolling(window=window, min_periods=window).std()

    diff = series - sma
    tol = 1e-12 * np.maximum(1.0, np.abs(sma))
    # Jika std <= toleransi pada window yang valid (seri datar), z-score = 0 -> nilai = 100.0
    z = np.where(
        std.isna() | diff.isna(),
        np.nan,
        np.where(std <= tol, 0.0, diff / std),
    )
    return pd.Series(100.0 + z, index=series.index, dtype=float)


def compute_asset_rrg(
    asset_series: pd.Series,
    benchmark_series: pd.Series,
    n_window: int = 20,
    m_roc: int = 5,
    trail_length: int = 20,
) -> dict[str, Any]:
    """Hitung RS, RS-Ratio, RS-Momentum, kuadran, dan trail untuk satu aset terhadap benchmark."""
    min_required = 2 * n_window + m_roc + trail_length

    paired = pd.DataFrame(
        {"asset": asset_series, "benchmark": benchmark_series}
    ).dropna()

    if len(paired) < min_required:
        return {
            "sufficient": False,
            "status": "data tidak cukup",
            "bar_count": len(paired),
            "min_bars": min_required,
            "trail": [],
            "latest": None,
        }

    # Hindari pembagian dengan nol pada harga benchmark
    bm_safe = paired["benchmark"].replace(0.0, np.nan)
    rs = (paired["asset"] / bm_safe).dropna()

    if len(rs) < min_required:
        return {
            "sufficient": False,
            "status": "data tidak cukup",
            "bar_count": len(rs),
            "min_bars": min_required,
            "trail": [],
            "latest": None,
        }

    rs_ratio = _rolling_zscore_100(rs, n_window)

    # RoC(RS-Ratio, M) dengan penanganan pembagian nol jika RS-Ratio <= 0
    ratio_prev = rs_ratio.shift(m_roc).replace(0.0, np.nan)
    roc = (rs_ratio / ratio_prev - 1.0) * 100.0
    rs_momentum = _rolling_zscore_100(roc, n_window)

    valid = pd.DataFrame(
        {
            "rs": rs,
            "rs_ratio": rs_ratio,
            "rs_momentum": rs_momentum,
        }
    ).dropna()

    if len(valid) < trail_length:
        return {
            "sufficient": False,
            "status": "data tidak cukup",
            "bar_count": len(paired),
            "min_bars": min_required,
            "trail": [],
            "latest": None,
        }

    trail_df = valid.tail(trail_length)
    trail: list[dict[str, Any]] = []
    for ts, row in trail_df.iterrows():
        r_val = float(row["rs_ratio"])
        m_val = float(row["rs_momentum"])
        ts_str = ts.strftime("%Y-%m-%d %H:%M WIB") if hasattr(ts, "strftime") else str(ts)
        trail.append(
            {
                "timestamp": ts_str,
                "rs": float(row["rs"]),
                "rs_ratio": round(r_val, 4),
                "rs_momentum": round(m_val, 4),
                "quadrant": classify_quadrant(r_val, m_val),
            }
        )

    latest = trail[-1]
    return {
        "sufficient": True,
        "status": "ok",
        "bar_count": len(paired),
        "min_bars": min_required,
        "trail": trail,
        "latest": latest,
    }


def compute_combination_rrg(combo_data: dict[str, Any]) -> dict[str, Any]:
    """Hitung RRG untuk seluruh aset pada satu kombinasi (benchmark x timeframe)."""
    bm_id = combo_data["benchmark_id"]
    tf_id = combo_data["timeframe_id"]
    tf_cfg = config.TIMEFRAMES[tf_id]
    n_win = tf_cfg["n_window"]
    m_roc = tf_cfg["m_roc"]
    trail_len = tf_cfg["trail_length"]

    df = combo_data["aligned_df"]
    if not combo_data.get("sufficient", False) or df.empty or "benchmark" not in df.columns:
        return {
            "benchmark_id": bm_id,
            "benchmark_ticker": combo_data.get("benchmark_ticker", ""),
            "timeframe_id": tf_id,
            "trail_label": tf_cfg["trail_label"],
            "sufficient": False,
            "status": "data tidak cukup",
            "bar_count": combo_data.get("bar_count", 0),
            "min_bars": combo_data.get("min_bars", 2 * n_win + m_roc + trail_len),
            "data_as_of": combo_data.get("data_as_of", "-"),
            "stale": combo_data.get("stale", False),
            "loaded_assets": 0,
            "total_assets": combo_data.get("total_assets", 0),
            "assets": {},
        }

    bm_series = df["benchmark"]
    assets_result: dict[str, dict[str, Any]] = {}
    ok_count = 0

    for asset_id, meta in combo_data["asset_meta"].items():
        if asset_id not in df.columns:
            continue
        res = compute_asset_rrg(
            df[asset_id],
            bm_series,
            n_window=n_win,
            m_roc=m_roc,
            trail_length=trail_len,
        )
        res.update(
            {
                "id": asset_id,
                "label": meta["label"],
                "is_yield": meta["is_yield"],
                "note": meta["note"],
                "stale": meta["stale"],
            }
        )
        assets_result[asset_id] = res
        if res["sufficient"]:
            ok_count += 1

    return {
        "benchmark_id": bm_id,
        "benchmark_ticker": combo_data["benchmark_ticker"],
        "timeframe_id": tf_id,
        "trail_label": tf_cfg["trail_label"],
        "sufficient": ok_count > 0,
        "status": "ok" if ok_count > 0 else "data tidak cukup",
        "bar_count": combo_data["bar_count"],
        "min_bars": combo_data["min_bars"],
        "data_as_of": combo_data.get("data_as_of", "-"),
        "stale": combo_data["stale"],
        "loaded_assets": combo_data["loaded_assets"],
        "total_assets": combo_data["total_assets"],
        "assets": assets_result,
    }


def compute_all_rrg(all_data: dict[tuple[str, str], dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    """Hitung RRG untuk seluruh 6 kombinasi (benchmark x timeframe)."""
    return {key: compute_combination_rrg(val) for key, val in all_data.items()}


if __name__ == "__main__":
    from data import load_all_combinations

    print("=== VERIFIKASI TAHAP 2: PERHITUNGAN RRG ===")
    raw = load_all_combinations()
    rrg_all = compute_all_rrg(raw)

    for (bm_id, tf_id), res in rrg_all.items():
        print(
            f"\n[{bm_id} x {tf_id}] status={res['status']} | "
            f"bar={res['bar_count']} (min {res['min_bars']}) | "
            f"aset={res['loaded_assets']}/{res['total_assets']}"
        )
        for asset_id, ares in res["assets"].items():
            if ares["sufficient"] and ares["latest"]:
                lat = ares["latest"]
                print(
                    f"  - {ares['label']:18s} | Ratio={lat['rs_ratio']:7.2f} | "
                    f"Mom={lat['rs_momentum']:7.2f} | {lat['quadrant']:9s} | "
                    f"trail={len(ares['trail'])} titik"
                )
            else:
                print(f"  - {ares['label']:18s} | {ares['status']}")

    # Cetak detail trail 20 titik terakhir untuk 1 aset (Gold vs DXY 1D) untuk cek manual independen
    sample = rrg_all.get(("DXY", "1D"), {}).get("assets", {}).get("gold")
    if sample and sample["sufficient"]:
        print("\nDetail 20 titik terakhir Gold vs DXY (1D) untuk cek manual independen:")
        for pt in sample["trail"][-20:]:
            print(
                f"  {pt['timestamp']} | RS={pt['rs']:.4f} | "
                f"Ratio={pt['rs_ratio']:.4f} | Mom={pt['rs_momentum']:.4f} | {pt['quadrant']}"
            )
