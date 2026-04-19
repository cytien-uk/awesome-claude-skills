"""Fetch OHLCV and FX data for the Asian-market-signals pipeline.

Pulls daily bars via yfinance for:
  - Indices: 0050.TW, ^TWII, ^N225
  - AI supply chain basket (TW + JP) — see ai_supply_chain.md
  - US AI proxies: NVDA, SMH (SOXX alternative), QQQ
  - FX: USD/TWD (TWD=X), USD/JPY (JPY=X)
  - Volatility proxies: ^VIX (US), ^VXN (Nasdaq vol)

Caches results under scripts/cache/{ticker}.csv. If the network is unavailable,
the loader falls back to cache and marks the run as STALE.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)

INDICES = ["0050.TW", "^TWII", "^N225"]

AI_BASKET_TW = [
    "2330.TW",  # TSMC
    "2317.TW",  # Hon Hai (Foxconn) — AI server ODM
    "2454.TW",  # MediaTek
    "2382.TW",  # Quanta — AI server
    "3231.TW",  # Wistron — AI server
    "3711.TW",  # ASE — advanced packaging
    "2308.TW",  # Delta — power for AI DC
    "3034.TW",  # Novatek
]

AI_BASKET_JP = [
    "8035.T",   # Tokyo Electron — WFE
    "6857.T",   # Advantest — HBM/AI test
    "6920.T",   # Lasertec — EUV mask inspection
    "6146.T",   # Disco — dicing/grinding
    "6723.T",   # Renesas — auto/AI MCU
    "6758.T",   # Sony — CIS sensors
    "9984.T",   # SoftBank Group — Arm exposure
    "4063.T",   # Shin-Etsu Chemical — silicon wafers
]

US_AI_PROXIES = ["NVDA", "SMH", "QQQ"]
FX = ["TWD=X", "JPY=X"]
VOL = ["^VIX", "^VXN"]


@dataclass
class FetchResult:
    frames: dict[str, pd.DataFrame] = field(default_factory=dict)
    stale: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    asof: dt.date = field(default_factory=dt.date.today)

    def to_meta(self) -> dict:
        return {
            "asof": self.asof.isoformat(),
            "stale": self.stale,
            "failed": self.failed,
            "tickers": sorted(self.frames.keys()),
        }


def _cache_path(ticker: str) -> Path:
    safe = ticker.replace("^", "_idx_").replace("=", "_eq_").replace("/", "_")
    return CACHE_DIR / f"{safe}.csv"


def _load_cache(ticker: str) -> pd.DataFrame | None:
    path = _cache_path(ticker)
    if not path.exists():
        return None
    df = pd.read_csv(path, parse_dates=["Date"], index_col="Date")
    return df


def _save_cache(ticker: str, df: pd.DataFrame) -> None:
    df.to_csv(_cache_path(ticker), index_label="Date")


def fetch_one(ticker: str, period: str = "5y", interval: str = "1d") -> tuple[pd.DataFrame | None, bool]:
    """Return (frame, used_cache). frame is None on total failure."""
    try:
        import yfinance as yf  # imported lazily so the script can still load cache offline

        df = yf.download(
            ticker,
            period=period,
            interval=interval,
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        if df is None or df.empty:
            raise RuntimeError("empty response")
        # yfinance can return MultiIndex columns when tickers is a list — flatten just in case
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        _save_cache(ticker, df)
        return df, False
    except Exception as exc:  # network, rate limit, dns, etc.
        cached = _load_cache(ticker)
        if cached is not None and not cached.empty:
            print(f"[warn] {ticker}: live fetch failed ({exc}); using cache", file=sys.stderr)
            return cached, True
        print(f"[error] {ticker}: live fetch failed and no cache available ({exc})", file=sys.stderr)
        return None, False


def fetch_all(
    indices: list[str] | None = None,
    include_ai: bool = True,
    include_us: bool = True,
    include_fx: bool = True,
    include_vol: bool = True,
    period: str = "5y",
) -> FetchResult:
    indices = indices or INDICES
    tickers: list[str] = list(indices)
    if include_ai:
        tickers += AI_BASKET_TW + AI_BASKET_JP
    if include_us:
        tickers += US_AI_PROXIES
    if include_fx:
        tickers += FX
    if include_vol:
        tickers += VOL

    result = FetchResult()
    # Stale threshold: if cached last bar is older than 3 calendar days, mark stale
    stale_cutoff = dt.date.today() - dt.timedelta(days=3)

    for tkr in tickers:
        df, used_cache = fetch_one(tkr, period=period)
        if df is None:
            result.failed.append(tkr)
            continue
        result.frames[tkr] = df
        last_bar = df.index.max().date() if not df.empty else None
        if used_cache or (last_bar and last_bar < stale_cutoff):
            result.stale.append(tkr)
    return result


def main() -> int:
    p = argparse.ArgumentParser(description="Fetch market data for Asian signal pipeline")
    p.add_argument("--period", default="5y", help="yfinance period (default 5y)")
    p.add_argument("--no-ai", action="store_true")
    p.add_argument("--no-us", action="store_true")
    p.add_argument("--no-fx", action="store_true")
    p.add_argument("--no-vol", action="store_true")
    p.add_argument("--meta-out", default=None, help="Write a JSON metadata summary")
    args = p.parse_args()

    res = fetch_all(
        include_ai=not args.no_ai,
        include_us=not args.no_us,
        include_fx=not args.no_fx,
        include_vol=not args.no_vol,
        period=args.period,
    )
    meta = res.to_meta()
    print(json.dumps(meta, indent=2))
    if args.meta_out:
        Path(args.meta_out).write_text(json.dumps(meta, indent=2))
    return 0 if not res.failed else 2


if __name__ == "__main__":
    sys.exit(main())
