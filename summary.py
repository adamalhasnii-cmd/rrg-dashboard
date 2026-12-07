"""Generator ringkasan otomatis berbasis aturan (tanpa LLM/API eksternal)."""

from __future__ import annotations

import math
from typing import Any

# Urutan siklus searah jarum jam untuk cek kedekatan kuadran
_QUADRANT_INDEX = {
    "Improving": 0,
    "Leading": 1,
    "Weakening": 2,
    "Lagging": 3,
}


def _describe_direction(dx: float, dy: float) -> str:
    """Deskripsikan arah gerak pada bidang (RS-Ratio, RS-Momentum)."""
    horiz = ""
    vert = ""
    if abs(dx) >= 0.05:
        horiz = "kanan" if dx > 0 else "kiri"
    if abs(dy) >= 0.05:
        vert = "atas" if dy > 0 else "bawah"

    if horiz and vert:
        return f"ke {horiz} {vert}"
    if horiz:
        return f"ke {horiz}"
    if vert:
        return f"ke {vert}"
    return "relatif datar"


def _classify_tf_alignment(quadrants: list[str]) -> str:
    """Klasifikasikan konfirmasi antar-timeframe: 'searah', 'bertentangan', atau 'campuran'."""
    if not quadrants:
        return "campuran"
    unique_q = set(quadrants)
    if "Leading" in unique_q and "Lagging" in unique_q:
        return "bertentangan"
    if len(unique_q) == 1:
        return "searah"
    if len(unique_q) == 2:
        q_list = list(unique_q)
        i1, i2 = _QUADRANT_INDEX[q_list[0]], _QUADRANT_INDEX[q_list[1]]
        diff = abs(i1 - i2)
        # Berdekatan pada siklus 4 kuadran (selisih 1 atau 3)
        if diff in (1, 3):
            return "searah"
    return "campuran"


def build_combo_summary(
    bm_id: str,
    tf_id: str,
    rrg_all: dict[tuple[str, str], dict[str, Any]],
) -> list[str]:
    """Hasilkan maksimal 5 poin ringkasan deskriptif (rule-based) untuk satu kombinasi."""
    combo = rrg_all.get((bm_id, tf_id))
    if not combo:
        return ["Data kombinasi tidak ditemukan."]

    data_as_of = combo.get("data_as_of", "-")
    any_stale = bool(combo.get("stale", False)) or any(
        bool(a.get("stale", False)) for a in combo.get("assets", {}).values()
    )

    if not combo.get("sufficient", False):
        msg = (
            f"Data tidak cukup untuk {bm_id} × {tf_id} "
            f"({combo.get('bar_count', 0)}/{combo.get('min_bars', 65)} bar). "
            f"Data per {data_as_of}."
        )
        if any_stale:
            msg += " Peringatan: data stale terdeteksi."
        return [msg]

    valid_assets = [
        a for a in combo.get("assets", {}).values()
        if a.get("sufficient") and a.get("latest") and a.get("trail")
    ]
    if not valid_assets:
        return [f"Data tidak cukup untuk menghitung aset pada {bm_id} × {tf_id}. Data per {data_as_of}."]

    points: list[str] = []

    # 1. Kondisi sekarang: aset per kuadran, terkuat & terlemah
    by_q: dict[str, list[str]] = {"Leading": [], "Weakening": [], "Lagging": [], "Improving": []}
    for a in valid_assets:
        by_q[a["latest"]["quadrant"]].append(a["label"])
    q_parts = [f"{q}: {', '.join(names)}" for q, names in by_q.items() if names]
    strongest = max(valid_assets, key=lambda a: a["latest"]["rs_ratio"])
    weakest = min(valid_assets, key=lambda a: a["latest"]["rs_ratio"])
    points.append(
        f"Kondisi sekarang — {'; '.join(q_parts)}. "
        f"Terkuat: {strongest['label']} (Ratio {strongest['latest']['rs_ratio']:.2f}), "
        f"Terlemah: {weakest['label']} (Ratio {weakest['latest']['rs_ratio']:.2f})."
    )

    # 2. Perubahan kuadran: bandingkan trail[-2] dengan latest
    shifts: list[str] = []
    for a in valid_assets:
        trail = a["trail"]
        if len(trail) >= 2:
            prev_q = trail[-2]["quadrant"]
            curr_q = a["latest"]["quadrant"]
            if prev_q != curr_q:
                shifts.append(f"{a['label']} pindah dari {prev_q} ke {curr_q}")
    if shifts:
        points.append("Perubahan kuadran — " + "; ".join(shifts) + ".")
    else:
        points.append("Perubahan kuadran — Tidak ada perpindahan kuadran sejak bar sebelumnya.")

    # 3. Mover terbesar (jarak Euclid 5 bar lalu -> terbaru)
    best_mover = None
    best_dist = -1.0
    best_dx = 0.0
    best_dy = 0.0
    for a in valid_assets:
        trail = a["trail"]
        ref_idx = -6 if len(trail) >= 6 else 0
        ref_pt = trail[ref_idx]
        curr_pt = a["latest"]
        dx = curr_pt["rs_ratio"] - ref_pt["rs_ratio"]
        dy = curr_pt["rs_momentum"] - ref_pt["rs_momentum"]
        dist = math.hypot(dx, dy)
        if dist > best_dist:
            best_dist = dist
            best_mover = a["label"]
            best_dx = dx
            best_dy = dy

    if best_mover is not None:
        arah = _describe_direction(best_dx, best_dy)
        points.append(
            f"Mover terbesar (5 bar) — {best_mover} bergerak {arah} (jarak {best_dist:.2f} unit)."
        )

    # 4. Konfirmasi antar-timeframe untuk benchmark aktif
    tf_order = ["1H", "1D", "1W"]
    tf_summaries: list[str] = []
    for a in valid_assets:
        aid = a["id"]
        tf_q_strs: list[str] = []
        tf_qs: list[str] = []
        for tf_k in tf_order:
            tf_combo = rrg_all.get((bm_id, tf_k), {})
            tf_asset = tf_combo.get("assets", {}).get(aid)
            if tf_asset and tf_asset.get("sufficient") and tf_asset.get("latest"):
                q_val = tf_asset["latest"]["quadrant"]
                tf_q_strs.append(f"{tf_k} {q_val}")
                tf_qs.append(q_val)
        if tf_qs:
            status_align = _classify_tf_alignment(tf_qs)
            tf_summaries.append(f"{a['label']} ({', '.join(tf_q_strs)} → {status_align})")

    if tf_summaries:
        points.append("Konfirmasi antar-timeframe — " + "; ".join(tf_summaries) + ".")

    # 5. Peringatan & data_as_of
    warn_text = f"Data per {data_as_of}."
    if any_stale:
        warn_text += " Peringatan: sebagian data berstatus stale (fallback cache/batas toleransi)."
    else:
        warn_text += " Semua sumber data terbarui normal."
    points.append(warn_text)

    return points[:5]
