"""Konfigurasi benchmark, timeframe, kelas aset, dan parameter RRG."""

from pathlib import Path

# Direktori relatif terhadap root proyek (tanpa path absolut hardcode)
DATA_DIR = Path("data")
OUTPUT_HTML = Path("rrg_dashboard.html")

DISPLAY_TIMEZONE = "Asia/Jakarta"

# Buang bar terakhir jika periode bar tersebut belum selesai saat fetch
DROP_INCOMPLETE_BAR = True

# Interval auto-refresh halaman HTML (detik) - dipakai bersama oleh meta refresh dan countdown JS
REFRESH_SECONDS = 1800

# Parameter retry dengan exponential backoff
MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.5  # detik

# Ambang kelengkapan data minimum untuk benchmark (90% dari bar yang diharapkan)
BENCHMARK_MIN_COMPLETENESS = 0.90

# Benchmark yang tersedia di toggle dashboard.
# Untuk menambah benchmark baru, cukup tambahkan entri baru di dictionary ini.
BENCHMARKS = {
    "DXY": {
        "id": "DXY",
        "label": "DXY (US Dollar Index)",
        "ticker": "DX-Y.NYB",
        "fallback_ticker": "DX=F",
        "market_type": "fx",
    },
    "SPY": {
        "id": "SPY",
        "label": "SPY (S&P 500 ETF)",
        "ticker": "SPY",
        "fallback_ticker": None,
        "market_type": "us_equity",
    },
}

DEFAULT_BENCHMARK = "DXY"

# Timeframe yang tersedia di toggle dashboard.
# N (window) dan M (RoC) dapat diatur per timeframe.
TIMEFRAMES = {
    "1H": {
        "id": "1H",
        "label": "1H",
        "yf_interval": "1h",
        "binance_interval": "1h",
        "lookback_days": 60,
        "n_window": 20,
        "m_roc": 5,
        "trail_length": 20,
        "trail_label": "20h trail",
        "cache_subdir": "1h",
        # Estimasi bar FX ~23 jam/hari * 5/7 hari, equity ~6.5 jam/hari * 252/365 hari
        "expected_bars": {"fx": 950, "us_equity": 270},
    },
    "1D": {
        "id": "1D",
        "label": "1D",
        "yf_interval": "1d",
        "binance_interval": "1d",
        "lookback_days": 365 * 3,
        "n_window": 20,
        "m_roc": 5,
        "trail_length": 20,
        "trail_label": "20d trail",
        "cache_subdir": "1d",
        "expected_bars": {"fx": 750, "us_equity": 750},
    },
    "1W": {
        "id": "1W",
        "label": "1W",
        "yf_interval": "1wk",
        "binance_interval": "1w",
        "lookback_days": 365 * 8,
        "n_window": 20,
        "m_roc": 5,
        "trail_length": 20,
        "trail_label": "20w trail",
        "cache_subdir": "1w",
        "expected_bars": {"fx": 410, "us_equity": 410},
    },
}

DEFAULT_TIMEFRAME = "1D"

# Kelas aset yang dibandingkan terhadap benchmark aktif.
# Aset atau komponen yang ticker-nya sama dengan benchmark aktif akan otomatis dilewati.
ASSET_CLASSES = [
    {
        "id": "gold",
        "label": "Gold",
        "type": "single",
        "source": "yfinance",
        "tickers": ["GC=F"],
        "is_yield": False,
        "note": None,
    },
    {
        "id": "oil",
        "label": "Oil (WTI)",
        "type": "single",
        "source": "yfinance",
        "tickers": ["CL=F"],
        "is_yield": False,
        "note": None,
    },
    {
        "id": "us_10y",
        "label": "US 10Y Yield",
        "type": "single",
        "source": "yfinance",
        "tickers": ["^TNX"],
        "is_yield": True,
        "note": "Dihitung dari level yield (%), bukan harga.",
    },
    {
        "id": "us_stocks",
        "label": "US Stocks Basket",
        "type": "basket",
        "source": "yfinance",
        "tickers": ["QQQ", "DIA", "IWM"],
        "is_yield": False,
        "note": "Equal-weight return: QQQ, DIA, IWM",
    },
    {
        "id": "crypto",
        "label": "Crypto Basket",
        "type": "basket",
        "source": "binance",
        "tickers": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        "is_yield": False,
        "note": "Equal-weight return: BTC, ETH, SOL (Binance)",
    },
]

BINANCE_KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
