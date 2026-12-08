"""Generator dashboard RRG statis interaktif (Plotly tertanam, tanpa server)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from plotly.offline import get_plotlyjs

import config
from data import get_market_status, load_all_combinations
from rrg import compute_all_rrg
from summary import build_combo_summary

WIB_TZ = ZoneInfo(config.DISPLAY_TIMEZONE)


def build_dashboard_payload(rrg_all: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    """Susun payload JSON untuk seluruh 6 kombinasi (benchmark x timeframe)."""
    now_wib = datetime.now(WIB_TZ)
    benchmarks_meta = [
        {
            "id": bm_id,
            "label": bm_cfg["label"],
            "market_status": get_market_status(bm_id),
        }
        for bm_id, bm_cfg in config.BENCHMARKS.items()
    ]
    timeframes_meta = [
        {
            "id": tf_id,
            "label": tf_cfg["label"],
            "trail_label": tf_cfg["trail_label"],
        }
        for tf_id, tf_cfg in config.TIMEFRAMES.items()
    ]

    combos: dict[str, Any] = {}
    for (bm_id, tf_id), res in rrg_all.items():
        key = f"{bm_id}|{tf_id}"
        assets_list = list(res.get("assets", {}).values())
        combos[key] = {
            "benchmark_id": res["benchmark_id"],
            "benchmark_ticker": res["benchmark_ticker"],
            "timeframe_id": res["timeframe_id"],
            "trail_label": res["trail_label"],
            "data_as_of": res.get("data_as_of", "-"),
            "sufficient": res["sufficient"],
            "status": res["status"],
            "bar_count": res["bar_count"],
            "min_bars": res["min_bars"],
            "stale": res["stale"],
            "loaded_assets": res["loaded_assets"],
            "total_assets": res["total_assets"],
            "assets": assets_list,
            "summary": build_combo_summary(bm_id, tf_id, rrg_all),
        }

    return {
        "generated_at_wib": now_wib.strftime("%Y-%m-%d %H:%M WIB"),
        "generated_at_iso": now_wib.isoformat(),
        "refresh_seconds": config.REFRESH_SECONDS,
        "default_benchmark": config.DEFAULT_BENCHMARK,
        "default_timeframe": config.DEFAULT_TIMEFRAME,
        "benchmarks": benchmarks_meta,
        "timeframes": timeframes_meta,
        "combos": combos,
    }


def render_html(payload: dict[str, Any]) -> str:
    """Render satu file HTML statis dengan Plotly JS tertanam (offline-ready)."""
    plotly_js = get_plotlyjs()
    payload_json = json.dumps(payload, ensure_ascii=False)
    refresh_seconds = int(payload.get("refresh_seconds", config.REFRESH_SECONDS))

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta http-equiv="refresh" content="{refresh_seconds}" />
  <title>Relative Rotation Graph (RRG)</title>
  <style>
    :root {{
      --bg: #FAF7F2;
      --card: #FFFDF9;
      --border: #E6DFD3;
      --text: #2D2A26;
      --muted: #6E675F;
      --accent: #3B6E8C;
      --accent-soft: #E8F1F6;
      --warn-bg: #FFF3CD;
      --warn-border: #E6C665;
      --warn-text: #7A5A00;
      --err-bg: #FDECEC;
      --err-border: #E5A4A4;
      --err-text: #8A2B2B;
      --open-bg: #DFF2E4;
      --open-text: #1F6B3B;
      --closed-bg: #EFEAE2;
      --closed-text: #6E675F;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 12px;
      background: var(--bg);
      color: var(--text);
      font-family: ui-rounded, "SF Pro Rounded", "Nunito", "Quicksand", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }}
    .container {{
      max-width: 1080px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px;
      box-shadow: 0 2px 8px rgba(45, 42, 38, 0.04);
    }}
    .header-top {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    h1 {{
      margin: 0;
      font-size: 1.2rem;
      font-weight: 750;
      letter-spacing: -0.01em;
    }}
    .meta-pills {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      font-size: 0.78rem;
    }}
    .pill {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 4px 10px;
      border-radius: 999px;
      background: #F3EFE7;
      border: 1px solid var(--border);
      color: var(--text);
      font-weight: 600;
    }}
    .pill.open {{ background: var(--open-bg); color: var(--open-text); border-color: #B7E0C2; }}
    .pill.closed {{ background: var(--closed-bg); color: var(--closed-text); }}
    .pill.warn {{ background: var(--warn-bg); color: var(--warn-text); border-color: var(--warn-border); }}
    .banner {{
      margin-top: 10px;
      padding: 9px 12px;
      border-radius: 12px;
      font-size: 0.82rem;
      font-weight: 600;
      display: none;
    }}
    .banner.warn {{
      background: var(--warn-bg);
      border: 1px solid var(--warn-border);
      color: var(--warn-text);
    }}
    .banner.error {{
      background: var(--err-bg);
      border: 1px solid var(--err-border);
      color: var(--err-text);
    }}
    .controls {{
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .toggle-group {{
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .toggle-label {{
      font-size: 0.75rem;
      font-weight: 700;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .segmented {{
      display: inline-flex;
      background: #EFE9DF;
      border-radius: 12px;
      padding: 3px;
      gap: 3px;
      width: fit-content;
      max-width: 100%;
    }}
    .seg-btn {{
      border: none;
      background: transparent;
      color: var(--muted);
      font-family: inherit;
      font-size: 0.85rem;
      font-weight: 700;
      padding: 7px 14px;
      border-radius: 9px;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .seg-btn.active {{
      background: var(--card);
      color: var(--text);
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
    }}
    .chart-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 6px;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .chart-title {{
      font-size: 0.95rem;
      font-weight: 700;
    }}
    .trail-badge {{
      font-size: 0.76rem;
      font-weight: 700;
      padding: 3px 9px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: var(--accent);
    }}
    #rrg-chart {{
      width: 100%;
      min-height: 360px;
      height: 58vh;
      max-height: 540px;
    }}
    .insufficient-box {{
      display: none;
      padding: 28px 16px;
      text-align: center;
      border-radius: 12px;
      background: var(--err-bg);
      border: 1px dashed var(--err-border);
      color: var(--err-text);
      font-weight: 600;
      font-size: 0.9rem;
    }}
    .table-wrap {{
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.84rem;
    }}
    th {{
      text-align: left;
      font-size: 0.74rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
      padding: 8px 6px;
      border-bottom: 1px solid var(--border);
    }}
    td {{
      padding: 9px 6px;
      border-bottom: 1px solid #F1ECE3;
      vertical-align: middle;
    }}
    tr.asset-row {{
      cursor: pointer;
      transition: background 0.12s ease;
    }}
    tr.asset-row:hover, tr.asset-row.selected {{
      background: #F5EFE5;
    }}
    .q-group-row td {{
      background: #F7F2E9;
      font-weight: 800;
      font-size: 0.78rem;
      color: var(--muted);
      padding: 6px 8px;
    }}
    .q-badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
    }}
    .q-Leading {{ background: #D9F2E0; color: #1E6B38; }}
    .q-Weakening {{ background: #FCF0C2; color: #7C5C00; }}
    .q-Lagging {{ background: #FADCD9; color: #8B2B2B; }}
    .q-Improving {{ background: #DCEAF6; color: #24577A; }}
    .yield-tag {{
      display: inline-block;
      margin-left: 4px;
      padding: 1px 6px;
      border-radius: 6px;
      font-size: 0.68rem;
      font-weight: 700;
      background: #EFE7DA;
      color: #6E583B;
    }}
    .minibar {{
      display: flex;
      align-items: center;
      gap: 2px;
      height: 22px;
      min-width: 72px;
    }}
    .minibar-col {{
      flex: 1;
      height: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .minibar-rect {{
      width: 100%;
      border-radius: 2px;
      min-height: 2px;
    }}
    .detail-panel {{
      display: none;
      margin-top: 10px;
      padding: 12px;
      border-radius: 12px;
      background: #F8F4EC;
      border: 1px solid var(--border);
    }}
    .detail-header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 8px;
      gap: 8px;
    }}
    .detail-title {{
      font-weight: 750;
      font-size: 0.9rem;
    }}
    .close-btn {{
      border: 1px solid var(--border);
      background: var(--card);
      border-radius: 8px;
      padding: 3px 9px;
      font-family: inherit;
      font-size: 0.76rem;
      font-weight: 700;
      cursor: pointer;
    }}
    .reading-guide {{
      font-size: 0.8rem;
      color: var(--muted);
    }}
    .reading-guide strong {{ color: var(--text); }}
    .summary-list {{
      margin: 6px 0 0 0;
      padding-left: 18px;
      display: flex;
      flex-direction: column;
      gap: 5px;
      font-size: 0.83rem;
      color: var(--text);
    }}
    .summary-list li {{
      line-height: 1.4;
    }}
    .summary-details summary {{
      cursor: pointer;
      list-style: none;
      display: flex;
      justify-content: space-between;
      align-items: center;
      user-select: none;
    }}
    .summary-details summary::-webkit-details-marker {{
      display: none;
    }}
    .summary-hint {{
      font-size: 0.75rem;
      color: var(--muted);
      font-weight: 600;
    }}
    .summary-details[open] .summary-hint::after {{
      content: "Tutup ▲";
    }}
    .summary-details:not([open]) .summary-hint::after {{
      content: "Buka ▼";
    }}

    @media (min-width: 680px) {{
      body {{ padding: 20px; }}
      .header-top {{
        flex-direction: row;
        justify-content: space-between;
        align-items: center;
      }}
      .controls {{
        flex-direction: row;
        justify-content: space-between;
        align-items: flex-end;
      }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="card">
      <div class="header-top">
        <h1>Relative Rotation Graph (RRG)</h1>
        <div class="meta-pills">
          <span class="pill" id="pill-updated">Update: -</span>
          <span class="pill" id="pill-reload">Reload dalam --:--</span>
        </div>
      </div>
      <div class="banner warn" id="stale-banner">
        Peringatan: Data stale terdeteksi (menggunakan fallback cache atau aset melewati batas toleransi penyejajaran).
      </div>
    </div>

    <div class="card">
      <div class="controls">
        <div class="toggle-group">
          <span class="toggle-label">Benchmark</span>
          <div class="segmented" id="bm-toggle"></div>
        </div>
        <div class="toggle-group">
          <span class="toggle-label">Timeframe</span>
          <div class="segmented" id="tf-toggle"></div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="chart-header">
        <span class="chart-title" id="chart-title">RRG Chart</span>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="segmented" id="trail-toggle" style="padding:2px;">
            <button class="seg-btn active" data-trail="10" style="padding:4px 10px;font-size:0.75rem;">Trail: 10</button>
            <button class="seg-btn" data-trail="20" style="padding:4px 10px;font-size:0.75rem;">20</button>
          </div>
          <span class="trail-badge" id="trail-badge">10d trail</span>
        </div>
      </div>
      <div id="insufficient-box" class="insufficient-box"></div>
      <div id="rrg-chart"></div>
    </div>

    <div class="card" id="summary-card">
      <details class="summary-details">
        <summary>
          <span class="chart-title" id="summary-title">Ringkasan</span>
          <span class="summary-hint"></span>
        </summary>
        <ul class="summary-list" id="summary-list" style="margin-top:10px;"></ul>
      </details>
    </div>

    <div class="card">
      <div class="chart-header">
        <span class="chart-title">Ringkasan per Kuadran</span>
        <span style="font-size:0.75rem;color:var(--muted);">Klik baris untuk detail trail</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Class</th>
              <th>Quadrant</th>
              <th>Ratio</th>
              <th>Mom</th>
              <th>20 Bar</th>
            </tr>
          </thead>
          <tbody id="rrg-tbody"></tbody>
        </table>
      </div>
      <div class="detail-panel" id="detail-panel">
        <div class="detail-header">
          <span class="detail-title" id="detail-title">Detail Trail</span>
          <button class="close-btn" id="detail-close">Tutup</button>
        </div>
        <div class="table-wrap" style="max-height:240px;overflow-y:auto;">
          <table>
            <thead>
              <tr>
                <th>Waktu (WIB)</th>
                <th>RS</th>
                <th>Ratio</th>
                <th>Mom</th>
                <th>Kuadran</th>
              </tr>
            </thead>
            <tbody id="detail-tbody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="card reading-guide">
      <strong>Cara Baca RRG:</strong>
      <strong>RS-Ratio &gt; 100</strong> berarti aset mengalahkan benchmark;
      <strong>RS-Momentum &gt; 100</strong> berarti keunggulan relatif sedang membesar.
      Rotasi umumnya bergerak <strong>searah jarum jam</strong>:
      <em>Improving</em> &rarr; <em>Leading</em> &rarr; <em>Weakening</em> &rarr; <em>Lagging</em>.
      Catatan: <strong>US 10Y Yield (^TNX)</strong> dihitung dari level yield (%), bukan harga obligasi.
    </div>
  </div>

  <script>{plotly_js}</script>
  <script>
    const PAYLOAD = {payload_json};
    let activeBm = PAYLOAD.default_benchmark;
    let activeTf = PAYLOAD.default_timeframe;
    let trailLimit = 10;
    let selectedAssetId = null;

    const ASSET_COLORS = {{
      gold: "#C98A1C",
      oil: "#7A4E2D",
      us_10y: "#4B6A88",
      us_stocks: "#2C7A5B",
      crypto: "#7C4D9E"
    }};

    const QUADRANT_ORDER = ["Leading", "Weakening", "Lagging", "Improving"];

    function initToggles() {{
      const bmWrap = document.getElementById("bm-toggle");
      bmWrap.innerHTML = "";
      PAYLOAD.benchmarks.forEach((bm) => {{
        const btn = document.createElement("button");
        btn.className = "seg-btn" + (bm.id === activeBm ? " active" : "");
        btn.textContent = bm.id;
        btn.onclick = () => {{
          activeBm = bm.id;
          selectedAssetId = null;
          updateToggleButtons();
          renderAll();
        }};
        bmWrap.appendChild(btn);
      }});

      const tfWrap = document.getElementById("tf-toggle");
      tfWrap.innerHTML = "";
      PAYLOAD.timeframes.forEach((tf) => {{
        const btn = document.createElement("button");
        btn.className = "seg-btn" + (tf.id === activeTf ? " active" : "");
        btn.textContent = tf.label;
        btn.onclick = () => {{
          activeTf = tf.id;
          selectedAssetId = null;
          updateToggleButtons();
          renderAll();
        }};
        tfWrap.appendChild(btn);
      }});
      document.querySelectorAll("#trail-toggle .seg-btn").forEach((b) => {{
        b.onclick = () => {{
          trailLimit = Number(b.dataset.trail);
          updateToggleButtons();
          renderAll();
        }};
      }});
    }}

    function updateToggleButtons() {{
      document.querySelectorAll("#bm-toggle .seg-btn").forEach((b) => {{
        b.classList.toggle("active", b.textContent === activeBm);
      }});
      document.querySelectorAll("#tf-toggle .seg-btn").forEach((b) => {{
        b.classList.toggle("active", b.textContent === activeTf);
      }});
      document.querySelectorAll("#trail-toggle .seg-btn").forEach((b) => {{
        b.classList.toggle("active", Number(b.dataset.trail) === trailLimit);
      }});
    }}

    function buildMiniBar(trail) {{
      if (!trail || !trail.length) return "-";
      const vals = trail.map((p) => p.rs_ratio - 100.0);
      const maxAbs = Math.max(0.5, ...vals.map((v) => Math.abs(v)));
      const cols = vals.map((v) => {{
        const pct = Math.min(100, Math.max(12, Math.round((Math.abs(v) / maxAbs) * 100)));
        const color = v >= 0 ? "#2E8B57" : "#C95B5B";
        return `<div class="minibar-col"><div class="minibar-rect" style="height:${{pct}}%;background:${{color}};"></div></div>`;
      }}).join("");
      return `<div class="minibar">${{cols}}</div>`;
    }}

    function renderHeader(combo) {{
      document.getElementById("pill-updated").textContent = "Update: " + PAYLOAD.generated_at_wib;

      const anyAssetStale = (combo.assets || []).some((a) => a.stale);
      const staleBanner = document.getElementById("stale-banner");
      staleBanner.style.display = (combo.stale || anyAssetStale) ? "block" : "none";

      document.getElementById("chart-title").textContent =
        `RRG vs ${{activeBm}} (${{combo.benchmark_ticker || activeBm}}) · ${{activeTf}}`;
      const unitSuffix = activeTf === "1H" ? "h" : (activeTf === "1W" ? "w" : "d");
      const shownCount = selectedAssetId ? 20 : trailLimit;
      document.getElementById("trail-badge").textContent = `${{shownCount}}${{unitSuffix}} trail`;
    }}

    const SHORT_LABELS = {{ gold: "GOLD", oil: "OIL", us_10y: "US10Y", us_stocks: "US", crypto: "CRYPTO" }};
    const SMOOTH_PASSES = 1;   // tampilan saja: haluskan titik tengah tail, titik terbaru tetap persis
    const SUBDIV = 6;          // jumlah titik sisipan per segmen (tail rapat)

    function hexToRgba(hex, a) {{
      const h = hex.replace("#", "");
      const r = parseInt(h.substring(0, 2), 16);
      const g = parseInt(h.substring(2, 4), 16);
      const b = parseInt(h.substring(4, 6), 16);
      return `rgba(${{r}},${{g}},${{b}},${{a}})`;
    }}

    function smoothTail(pts, passes) {{
      let cur = pts.map((p) => ({{ x: p.x, y: p.y }}));
      for (let k = 0; k < passes; k++) {{
        const nxt = cur.map((p) => ({{ x: p.x, y: p.y }}));
        for (let i = 1; i < cur.length - 1; i++) {{
          nxt[i].x = (cur[i - 1].x + 2 * cur[i].x + cur[i + 1].x) / 4;
          nxt[i].y = (cur[i - 1].y + 2 * cur[i].y + cur[i + 1].y) / 4;
        }}
        cur = nxt;
      }}
      return cur;
    }}

    function catmullRom(pts, sub) {{
      const n = pts.length;
      if (n < 3) return pts.slice();
      const out = [];
      for (let i = 0; i < n - 1; i++) {{
        const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(n - 1, i + 2)];
        for (let s = 0; s < sub; s++) {{
          const t = s / sub, t2 = t * t, t3 = t2 * t;
          const f = (a, b, c, d) =>
            0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3);
          out.push({{ x: f(p0.x, p1.x, p2.x, p3.x), y: f(p0.y, p1.y, p2.y, p3.y) }});
        }}
      }}
      out.push({{ x: pts[n - 1].x, y: pts[n - 1].y }});
      return out;
    }}

    function computeLabelPositions(validAssets, dirs) {{
      const candidates = ["middle right", "top center", "bottom center", "middle left", "top right", "bottom left"];
      const positions = {{}};
      validAssets.forEach((a, idx) => {{
        const d = dirs[a.id];
        let chosenIdx = (d && d.ux > 0.5) ? 3 : 0; // panah ke kanan -> label di kiri
        const ax = a.latest.rs_ratio;
        const ay = a.latest.rs_momentum;
        for (let j = 0; j < idx; j++) {{
          const other = validAssets[j];
          const dist = Math.hypot(ax - other.latest.rs_ratio, ay - other.latest.rs_momentum);
          if (dist < 0.4) {{
            const used = positions[other.id];
            chosenIdx = (candidates.indexOf(used) + 1) % candidates.length;
          }}
        }}
        positions[a.id] = candidates[chosenIdx];
      }});
      return positions;
    }}

    function renderChart(combo) {{
      const chartEl = document.getElementById("rrg-chart");
      const insuffEl = document.getElementById("insufficient-box");

      if (!combo.sufficient) {{
        chartEl.style.display = "none";
        insuffEl.style.display = "block";
        insuffEl.textContent =
          `Data tidak cukup untuk ${{activeBm}} × ${{activeTf}} ` +
          `(${{combo.bar_count}} bar tersedia, minimum ${{combo.min_bars}} bar diperlukan).`;
        return;
      }}

      insuffEl.style.display = "none";
      chartEl.style.display = "block";

      const validAssets = (combo.assets || []).filter((a) => a.sufficient && a.trail && a.trail.length);

      // Siapkan tail halus per aset
      const prepared = {{}};
      let maxDev = 2.5;
      validAssets.forEach((a) => {{
        const isSel = selectedAssetId === a.id;
        const sliceLen = isSel ? a.trail.length : Math.min(trailLimit, a.trail.length);
        const raw = a.trail.slice(-sliceLen).map((p) => ({{ x: p.rs_ratio, y: p.rs_momentum }}));
        const smooth = smoothTail(raw, SMOOTH_PASSES);
        const dense = catmullRom(smooth, SUBDIV);
        prepared[a.id] = {{ dense }};
        dense.forEach((p) => {{
          maxDev = Math.max(maxDev, Math.abs(p.x - 100), Math.abs(p.y - 100));
        }});
        const last = a.latest;
        maxDev = Math.max(maxDev, Math.abs(last.rs_ratio - 100), Math.abs(last.rs_momentum - 100));
      }});
      const pad = maxDev * 1.18;
      const minX = 100 - pad, maxX = 100 + pad;
      const minY = 100 - pad, maxY = 100 + pad;

      const M = {{ l: 30, r: 14, t: 14, b: 34 }};
      const plotW = Math.max(120, chartEl.clientWidth - M.l - M.r);
      const plotH = Math.max(120, chartEl.clientHeight - M.t - M.b);
      const sx = plotW / (maxX - minX);
      const sy = plotH / (maxY - minY);

      // Arah panah (dalam piksel layar) dari bagian akhir tail
      const dirs = {{}};
      validAssets.forEach((a) => {{
        const d = prepared[a.id].dense;
        const n = d.length;
        const back = Math.min(n - 1, Math.round(SUBDIV * 1.5));
        const dxp = (d[n - 1].x - d[n - 1 - back].x) * sx;
        const dyp = -(d[n - 1].y - d[n - 1 - back].y) * sy;
        const len = Math.hypot(dxp, dyp);
        dirs[a.id] = len < 1.5 ? null : {{ ux: dxp / len, uy: dyp / len }};
      }});

      const labelPositions = computeLabelPositions(validAssets, dirs);
      const traces = [];
      const arrows = [];

      validAssets.forEach((a) => {{
        const color = ASSET_COLORS[a.id] || "#3B6E8C";
        const isSelected = selectedAssetId === a.id;
        const isDimmed = selectedAssetId && !isSelected;
        const traceOpacity = isDimmed ? 0.12 : 1.0;
        const dense = prepared[a.id].dense;
        const n = dense.length;

        const sizes = dense.map((_, i) => {{
          const t = n <= 1 ? 1 : i / (n - 1);
          return 1.8 + 3.2 * Math.pow(t, 1.3) + (isSelected ? 0.8 : 0);
        }});
        const opac = dense.map((_, i) => {{
          const t = n <= 1 ? 1 : i / (n - 1);
          return 0.12 + 0.8 * Math.pow(t, 1.1);
        }});

        traces.push({{
          x: dense.map((p) => p.x),
          y: dense.map((p) => p.y),
          mode: "lines+markers",
          showlegend: false,
          opacity: traceOpacity,
          line: {{ color: hexToRgba(color, isSelected ? 0.55 : 0.35), width: isSelected ? 2 : 1.2 }},
          marker: {{ size: sizes, color: color, opacity: opac, line: {{ width: 0 }} }},
          hoverinfo: "skip",
        }});

        const last = a.latest;
        traces.push({{
          x: [last.rs_ratio],
          y: [last.rs_momentum],
          mode: "markers+text",
          showlegend: false,
          opacity: traceOpacity,
          marker: {{
            size: isSelected ? 17 : 14,
            color: color,
            line: {{ color: "#FFFDF9", width: 2 }},
          }},
          text: [`<b>${{SHORT_LABELS[a.id] || a.label}}</b>`],
          textposition: labelPositions[a.id] || "middle right",
          textfont: {{ size: 12, color: "#1F1D1A", family: "inherit" }},
          hovertext: `${{a.label}} (${{last.quadrant}})<br>Ratio: ${{last.rs_ratio.toFixed(2)}} | Mom: ${{last.rs_momentum.toFixed(2)}}`,
          hoverinfo: "text",
        }});

        const dir = dirs[a.id];
        if (dir) {{
          const R = isSelected ? 10 : 9;   // jarak dari pusat titik ke pangkal panah (px)
          const L = 13;                    // panjang panah (px)
          const tipPx = R + L;
          arrows.push({{
            xref: "x", yref: "y",
            x: last.rs_ratio + (dir.ux * tipPx) / sx,
            y: last.rs_momentum - (dir.uy * tipPx) / sy,
            ax: -dir.ux * L, ay: -dir.uy * L,
            axref: "pixel", ayref: "pixel",
            showarrow: true,
            arrowhead: 2, arrowsize: 1.1, arrowwidth: 2.2,
            arrowcolor: color,
            opacity: traceOpacity,
            text: "",
          }});
        }}
      }});

      const qLabel = (text, color, x, y, xanchor, yanchor) => ({{
        xref: "paper", yref: "paper", x, y, xanchor, yanchor,
        text: `<b>${{text}}</b>`, showarrow: false,
        font: {{ size: 11, color }},
      }});

      const axisTitleFont = {{ size: 11, color: "#8A8176" }};
      const layout = {{
        margin: M,
        dragmode: false,
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        xaxis: {{
          title: {{ text: "<b>RS-RATIO →</b>", font: axisTitleFont, standoff: 6 }},
          range: [minX, maxX], showticklabels: false, showgrid: false,
          zeroline: false, showline: false, fixedrange: true, ticks: "",
        }},
        yaxis: {{
          title: {{ text: "<b>RS-MOMENTUM →</b>", font: axisTitleFont, standoff: 4 }},
          range: [minY, maxY], showticklabels: false, showgrid: false,
          zeroline: false, showline: false, fixedrange: true, ticks: "",
        }},
        shapes: [
          {{ type: "rect", xref: "x", yref: "y", x0: minX, x1: 100, y0: 100, y1: maxY, fillcolor: "#E8EBEA", line: {{ width: 0 }}, layer: "below" }},
          {{ type: "rect", xref: "x", yref: "y", x0: 100, x1: maxX, y0: 100, y1: maxY, fillcolor: "#E9ECDD", line: {{ width: 0 }}, layer: "below" }},
          {{ type: "rect", xref: "x", yref: "y", x0: minX, x1: 100, y0: minY, y1: 100, fillcolor: "#F3E4DE", line: {{ width: 0 }}, layer: "below" }},
          {{ type: "rect", xref: "x", yref: "y", x0: 100, x1: maxX, y0: minY, y1: 100, fillcolor: "#F8EBD3", line: {{ width: 0 }}, layer: "below" }},
          {{ type: "line", xref: "x", yref: "y", x0: 100, x1: 100, y0: minY, y1: maxY, line: {{ color: "#C9B48C", width: 1.2, dash: "dash" }}, layer: "below" }},
          {{ type: "line", xref: "x", yref: "y", x0: minX, x1: maxX, y0: 100, y1: 100, line: {{ color: "#C9B48C", width: 1.2, dash: "dash" }}, layer: "below" }},
        ],
        annotations: [
          qLabel("IMPROVING", "#8C8579", 0.015, 0.985, "left", "top"),
          qLabel("LEADING", "#8C8579", 0.985, 0.985, "right", "top"),
          qLabel("LAGGING", "#8C8579", 0.015, 0.015, "left", "bottom"),
          qLabel("WEAKENING", "#8C8579", 0.985, 0.015, "right", "bottom"),
          ...arrows,
        ],
        hovermode: "closest",
      }};

      Plotly.react(chartEl, traces, layout, {{ responsive: true, displayModeBar: false }});
    }}

    function renderTable(combo) {{
      const tbody = document.getElementById("rrg-tbody");
      tbody.innerHTML = "";
      const detailPanel = document.getElementById("detail-panel");
      if (!selectedAssetId) detailPanel.style.display = "none";

      if (!combo.sufficient) {{
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);padding:16px;">Data tidak cukup untuk menampilkan tabel.</td></tr>`;
        return;
      }}

      const grouped = {{ Leading: [], Weakening: [], Lagging: [], Improving: [] }};
      const insufficientAssets = [];
      (combo.assets || []).forEach((a) => {{
        if (a.sufficient && a.latest) {{
          grouped[a.latest.quadrant].push(a);
        }} else {{
          insufficientAssets.push(a);
        }}
      }});

      QUADRANT_ORDER.forEach((q) => {{
        if (!grouped[q].length) return;
        const grpRow = document.createElement("tr");
        grpRow.className = "q-group-row";
        grpRow.innerHTML = `<td colspan="5">${{q}} (${{grouped[q].length}})</td>`;
        tbody.appendChild(grpRow);

        grouped[q].forEach((a) => {{
          const tr = document.createElement("tr");
          tr.className = "asset-row" + (selectedAssetId === a.id ? " selected" : "");
          const yieldBadge = a.is_yield ? `<span class="yield-tag">Yield % level</span>` : "";
          const staleTag = a.stale ? `<span class="yield-tag" style="background:#FFF3CD;color:#7A5A00;">stale</span>` : "";
          tr.innerHTML = `
            <td><strong>${{a.label}}</strong>${{yieldBadge}}${{staleTag}}</td>
            <td><span class="q-badge q-${{q}}">${{q}}</span></td>
            <td>${{a.latest.rs_ratio.toFixed(2)}}</td>
            <td>${{a.latest.rs_momentum.toFixed(2)}}</td>
            <td>${{buildMiniBar(a.trail)}}</td>
          `;
          tr.onclick = () => {{
            selectedAssetId = (selectedAssetId === a.id) ? null : a.id;
            renderAll();
            if (selectedAssetId) showDetail(a);
          }};
          tbody.appendChild(tr);
        }});
      }});

      insufficientAssets.forEach((a) => {{
        const tr = document.createElement("tr");
        tr.innerHTML = `<td><strong>${{a.label}}</strong></td><td colspan="4" style="color:var(--muted);">Data tidak cukup</td>`;
        tbody.appendChild(tr);
      }});
    }}

    function showDetail(asset) {{
      const panel = document.getElementById("detail-panel");
      document.getElementById("detail-title").textContent =
        `Detail Trail: ${{asset.label}} (${{asset.trail.length}} bar)`;
      const dtbody = document.getElementById("detail-tbody");
      dtbody.innerHTML = [...asset.trail].reverse().map((pt) => `
        <tr>
          <td>${{pt.timestamp}}</td>
          <td>${{pt.rs.toFixed(4)}}</td>
          <td>${{pt.rs_ratio.toFixed(2)}}</td>
          <td>${{pt.rs_momentum.toFixed(2)}}</td>
          <td><span class="q-badge q-${{pt.quadrant}}">${{pt.quadrant}}</span></td>
        </tr>
      `).join("");
      panel.style.display = "block";
    }}

    document.getElementById("detail-close").onclick = () => {{
      selectedAssetId = null;
      document.getElementById("detail-panel").style.display = "none";
      renderAll();
    }};

    function renderSummary(combo) {{
      document.getElementById("summary-title").textContent =
        `Ringkasan (${{activeBm}} · ${{activeTf}})`;
      const ul = document.getElementById("summary-list");
      const pts = combo.summary || [];
      ul.innerHTML = pts.map((p) => `<li>${{p}}</li>`).join("");
    }}

    function renderAll() {{
      const key = `${{activeBm}}|${{activeTf}}`;
      const combo = PAYLOAD.combos[key];
      if (!combo) return;
      renderHeader(combo);
      renderSummary(combo);
      renderChart(combo);
      renderTable(combo);
      if (selectedAssetId) {{
        const found = (combo.assets || []).find((a) => a.id === selectedAssetId && a.sufficient);
        if (found) showDetail(found);
      }}
    }}

    initToggles();
    renderAll();

    // Hitung mundur menuju jadwal update 30 menit berikutnya (:00 / :30), tidak reset saat buka tab
    const totalRefreshSec = Number(PAYLOAD.refresh_seconds) || 1800;
    const intervalMs = totalRefreshSec * 1000;
    const nowInit = Date.now();
    let targetReloadMs = Math.ceil(nowInit / intervalMs) * intervalMs;
    if (targetReloadMs - nowInit < 5000) {{
      targetReloadMs += intervalMs;
    }}
    let reloadTriggered = false;
    function updateReloadCountdown() {{
      const remSec = Math.max(0, Math.floor((targetReloadMs - Date.now()) / 1000));
      const mm = String(Math.floor(remSec / 60)).padStart(2, "0");
      const ss = String(remSec % 60).padStart(2, "0");
      document.getElementById("pill-reload").textContent = `Reload dalam ${{mm}}:${{ss}}`;
      if (remSec === 0 && !reloadTriggered) {{
        reloadTriggered = true;
        window.location.reload();
      }}
    }}
    updateReloadCountdown();
    setInterval(updateReloadCountdown, 1000);

    let _rz;
    window.addEventListener("resize", () => {{
      clearTimeout(_rz);
      _rz = setTimeout(renderAll, 200);
    }});
  </script>
</body>
</html>
"""


def main() -> None:
    """Ambil data, hitung RRG 6 kombinasi, dan tulis file HTML statis."""
    all_data = load_all_combinations()
    rrg_all = compute_all_rrg(all_data)
    payload = build_dashboard_payload(rrg_all)
    html = render_html(payload)
    config.OUTPUT_HTML.write_text(html, encoding="utf-8")

    size_kb = config.OUTPUT_HTML.stat().st_size / 1024.0
    print(f"Dashboard berhasil dibuat: {config.OUTPUT_HTML} ({size_kb:.1f} KB)")
    default_key = f"{config.DEFAULT_BENCHMARK}|{config.DEFAULT_TIMEFRAME}"
    default_combo = payload["combos"][default_key]
    print(
        f"Kombinasi default ({default_key}): "
        f"aset={default_combo['loaded_assets']}/{default_combo['total_assets']}, "
        f"data_as_of={default_combo['data_as_of']}, stale={default_combo['stale']}"
    )


if __name__ == "__main__":
    main()