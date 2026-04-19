"""Multi-timeframe trend analysis for Taiwan 50 / Nikkei 225.

For each index, computes a sub-score in [-100, +100] aggregating four timeframes:
  - Weekly  (≈ 1m vs 3m bias)     — 4w SMA vs 13w SMA, plus weekly MACD histogram
  - Monthly (≈ 3m vs 12m bias)    — 3m SMA vs 12m SMA, plus monthly RSI
  - Quarterly (≈ 1y vs 2y bias)   — 4q SMA vs 8q SMA
  - Yearly  (multi-year position) — current price percentile in 5y range, ADX-style strength

Each timeframe contributes a score in [-100, +100], default weights:
  W=0.30, M=0.30, Q=0.25, Y=0.15
The horizon flag re-weights:
  - "short":     W=0.55, M=0.30, Q=0.10, Y=0.05
  - "tactical":  W=0.30, M=0.30, Q=0.25, Y=0.15  (default)
  - "strategic": W=0.10, M=0.25, Q=0.30, Y=0.35

The CLI prints a JSON blob suitable for the orchestrator.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from fetch_market_data import fetch_all

HORIZON_WEIGHTS = {
    "short":     {"W": 0.55, "M": 0.30, "Q": 0.10, "Y": 0.05},
    "tactical":  {"W": 0.30, "M": 0.30, "Q": 0.25, "Y": 0.15},
    "strategic": {"W": 0.10, "M": 0.25, "Q": 0.30, "Y": 0.35},
}


@dataclass
class TimeframeScore:
    score: float            # in [-100, +100]
    direction: str          # "+", "0", "-"
    detail: dict


@dataclass
class TrendResult:
    ticker: str
    weekly: TimeframeScore
    monthly: TimeframeScore
    quarterly: TimeframeScore
    yearly: TimeframeScore
    composite: float        # in [-100, +100]
    horizon: str

    def alignment_str(self) -> str:
        return "/".join([self.weekly.direction, self.monthly.direction,
                         self.quarterly.direction, self.yearly.direction])

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "horizon": self.horizon,
            "composite": round(self.composite, 1),
            "alignment": self.alignment_str(),
            "weekly": asdict(self.weekly),
            "monthly": asdict(self.monthly),
            "quarterly": asdict(self.quarterly),
            "yearly": asdict(self.yearly),
        }


def _direction(score: float, threshold: float = 15.0) -> str:
    if score > threshold:
        return "+"
    if score < -threshold:
        return "-"
    return "0"


def _sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=max(2, n // 2)).mean()


def _macd_hist(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.Series:
    ema_fast = s.ewm(span=fast, adjust=False).mean()
    ema_slow = s.ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    sig = macd.ewm(span=signal, adjust=False).mean()
    return macd - sig


def _rsi(s: pd.Series, n: int = 14) -> pd.Series:
    delta = s.diff()
    up = delta.clip(lower=0).rolling(n).mean()
    down = (-delta.clip(upper=0)).rolling(n).mean()
    rs = up / down.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _clip(x: float, lo: float = -100.0, hi: float = 100.0) -> float:
    if pd.isna(x):
        return 0.0
    return float(max(lo, min(hi, x)))


def _resample_close(daily: pd.DataFrame, rule: str) -> pd.Series:
    return daily["Close"].resample(rule).last().dropna()


def weekly_score(daily: pd.DataFrame) -> TimeframeScore:
    weekly = _resample_close(daily, "W-FRI")
    if len(weekly) < 14:
        return TimeframeScore(0.0, "0", {"reason": "insufficient_history"})
    sma_fast = _sma(weekly, 4).iloc[-1]
    sma_slow = _sma(weekly, 13).iloc[-1]
    last = weekly.iloc[-1]
    cross = (sma_fast - sma_slow) / sma_slow * 100  # %
    macd_h = _macd_hist(weekly).iloc[-1]
    macd_n = (macd_h / weekly.iloc[-1]) * 100 * 4   # scale ~ to a useful range
    # Combine: 60% MA cross direction, 40% MACD histogram momentum
    score = _clip(cross * 6 + macd_n * 2)
    return TimeframeScore(
        score=score,
        direction=_direction(score),
        detail={
            "last_close": round(float(last), 2),
            "sma4_vs_sma13_pct": round(float(cross), 2),
            "macd_hist": round(float(macd_h), 2),
        },
    )


def monthly_score(daily: pd.DataFrame) -> TimeframeScore:
    monthly = _resample_close(daily, "ME")
    if len(monthly) < 13:
        return TimeframeScore(0.0, "0", {"reason": "insufficient_history"})
    sma3 = _sma(monthly, 3).iloc[-1]
    sma12 = _sma(monthly, 12).iloc[-1]
    cross = (sma3 - sma12) / sma12 * 100
    rsi = _rsi(monthly, 6).iloc[-1]   # 6-month RSI on monthly bars
    rsi_score = (float(rsi) - 50) * 2 if not pd.isna(rsi) else 0.0
    score = _clip(cross * 5 + rsi_score * 0.5)
    return TimeframeScore(
        score=score,
        direction=_direction(score),
        detail={
            "sma3_vs_sma12_pct": round(float(cross), 2),
            "rsi6_monthly": round(float(rsi), 1) if not pd.isna(rsi) else None,
        },
    )


def quarterly_score(daily: pd.DataFrame) -> TimeframeScore:
    quarterly = _resample_close(daily, "QE")
    if len(quarterly) < 9:
        return TimeframeScore(0.0, "0", {"reason": "insufficient_history"})
    sma4 = _sma(quarterly, 4).iloc[-1]
    sma8 = _sma(quarterly, 8).iloc[-1]
    cross = (sma4 - sma8) / sma8 * 100
    qoq = (quarterly.iloc[-1] / quarterly.iloc[-2] - 1) * 100
    score = _clip(cross * 4 + qoq * 1.5)
    return TimeframeScore(
        score=score,
        direction=_direction(score),
        detail={
            "sma4q_vs_sma8q_pct": round(float(cross), 2),
            "qoq_return_pct": round(float(qoq), 2),
        },
    )


def yearly_score(daily: pd.DataFrame) -> TimeframeScore:
    if len(daily) < 252 * 2:
        return TimeframeScore(0.0, "0", {"reason": "insufficient_history"})
    last = daily["Close"].iloc[-1]
    win = daily["Close"].tail(252 * 5)  # up to 5y window
    pct_in_range = (last - win.min()) / (win.max() - win.min())
    pos_score = (pct_in_range - 0.5) * 2 * 100  # -100..+100
    yoy = (daily["Close"].iloc[-1] / daily["Close"].iloc[-min(252, len(daily) - 1)] - 1) * 100
    # Strength of trend: simple ADX-ish proxy via slope of 200d SMA
    sma200 = _sma(daily["Close"], 200)
    slope = (sma200.iloc[-1] / sma200.iloc[-21] - 1) * 100 if len(sma200.dropna()) > 21 else 0.0
    score = _clip(pos_score * 0.5 + yoy * 1.0 + slope * 5)
    return TimeframeScore(
        score=score,
        direction=_direction(score),
        detail={
            "pct_in_5y_range": round(float(pct_in_range), 3),
            "yoy_return_pct": round(float(yoy), 2),
            "sma200_slope_1m_pct": round(float(slope), 2),
        },
    )


def analyze(ticker: str, daily: pd.DataFrame, horizon: str = "tactical") -> TrendResult:
    if horizon not in HORIZON_WEIGHTS:
        raise ValueError(f"unknown horizon {horizon!r}")
    w = HORIZON_WEIGHTS[horizon]
    wk = weekly_score(daily)
    mo = monthly_score(daily)
    qt = quarterly_score(daily)
    yr = yearly_score(daily)
    composite = (
        w["W"] * wk.score
        + w["M"] * mo.score
        + w["Q"] * qt.score
        + w["Y"] * yr.score
    )
    return TrendResult(
        ticker=ticker,
        weekly=wk,
        monthly=mo,
        quarterly=qt,
        yearly=yr,
        composite=_clip(composite),
        horizon=horizon,
    )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--indices", nargs="+", default=["0050.TW", "^N225"])
    p.add_argument("--horizon", default="tactical", choices=list(HORIZON_WEIGHTS))
    args = p.parse_args()

    fetched = fetch_all(indices=args.indices, include_ai=False, include_us=False,
                        include_fx=False, include_vol=False)
    out = []
    for tkr in args.indices:
        df = fetched.frames.get(tkr)
        if df is None or df.empty:
            print(f"[error] no data for {tkr}", file=sys.stderr)
            continue
        out.append(analyze(tkr, df, args.horizon).to_dict())
    print(json.dumps({"horizon": args.horizon, "results": out}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
