"""Unit test untuk generator ringkasan otomatis di summary.py."""

from summary import build_combo_summary


def _make_asset(
    asset_id: str,
    label: str,
    trail_pts: list[tuple[float, float, str]],
    stale: bool = False,
) -> dict:
    trail = [
        {
            "timestamp": f"2026-12-0{i+1} 12:00 WIB",
            "rs": 1.0,
            "rs_ratio": r,
            "rs_momentum": m,
            "quadrant": q,
        }
        for i, (r, m, q) in enumerate(trail_pts)
    ]
    return {
        "id": asset_id,
        "label": label,
        "sufficient": True,
        "stale": stale,
        "trail": trail,
        "latest": trail[-1],
    }


def test_summary_detects_quadrant_shift_and_mover():
    """Perpindahan kuadran dari trail[-2] ke latest dan mover terbesar terdeteksi."""
    gold = _make_asset(
        "gold",
        "Gold",
        [
            (98.0, 100.2, "Improving"),
            (98.5, 100.3, "Improving"),
            (99.0, 100.4, "Improving"),
            (99.3, 100.5, "Improving"),
            (99.7, 100.6, "Improving"),
            (101.2, 101.1, "Leading"),
        ],
    )
    oil = _make_asset(
        "oil",
        "Oil (WTI)",
        [
            (99.0, 99.5, "Lagging"),
            (99.1, 99.5, "Lagging"),
            (99.1, 99.4, "Lagging"),
            (99.2, 99.4, "Lagging"),
            (99.2, 99.5, "Lagging"),
            (99.3, 99.6, "Lagging"),
        ],
    )
    rrg_all = {
        ("DXY", "1H"): {
            "sufficient": True,
            "data_as_of": "2026-12-07 15:00 WIB",
            "stale": False,
            "assets": {"gold": gold, "oil": oil},
        },
        ("DXY", "1D"): {
            "sufficient": True,
            "data_as_of": "2026-12-04 12:00 WIB",
            "stale": False,
            "assets": {"gold": gold, "oil": oil},
        },
        ("DXY", "1W"): {
            "sufficient": True,
            "data_as_of": "2026-11-30 12:00 WIB",
            "stale": False,
            "assets": {
                "gold": _make_asset("gold", "Gold", [(99.0, 100.4, "Improving")]),
                "oil": _make_asset("oil", "Oil (WTI)", [(101.0, 101.0, "Leading")]),
            },
        },
    }

    pts = build_combo_summary("DXY", "1D", rrg_all)
    assert len(pts) == 5
    assert "Gold pindah dari Improving ke Leading" in pts[1]
    assert "Gold" in pts[2]  # Mover terbesar
    assert "ke kanan atas" in pts[2]
    assert "Gold (1H Leading, 1D Leading, 1W Improving → searah)" in pts[3]
    assert "Oil (WTI) (1H Lagging, 1D Lagging, 1W Leading → bertentangan)" in pts[3]


def test_summary_no_quadrant_shift():
    """Bila tidak ada perubahan kuadran antara trail[-2] dan latest, tampilkan pesan standar."""
    gold = _make_asset(
        "gold",
        "Gold",
        [(101.0, 101.0, "Leading"), (101.2, 101.1, "Leading")],
    )
    rrg_all = {
        ("DXY", "1D"): {
            "sufficient": True,
            "data_as_of": "2026-12-04 12:00 WIB",
            "stale": False,
            "assets": {"gold": gold},
        }
    }

    pts = build_combo_summary("DXY", "1D", rrg_all)
    assert len(pts) == 5
    assert pts[1] == "Perubahan kuadran — Tidak ada perpindahan kuadran sejak bar sebelumnya."


def test_summary_insufficient_data_skips_other_points():
    """Bila kombinasi berstatus data tidak cukup, hanya tampilkan poin peringatan dan lewati poin 1-4."""
    rrg_all = {
        ("SPY", "1H"): {
            "sufficient": False,
            "bar_count": 40,
            "min_bars": 65,
            "data_as_of": "2026-12-05 03:30 WIB",
            "stale": True,
            "assets": {},
        }
    }

    pts = build_combo_summary("SPY", "1H", rrg_all)
    assert len(pts) == 1
    assert "Data tidak cukup" in pts[0]
    assert "stale" in pts[0].lower()
