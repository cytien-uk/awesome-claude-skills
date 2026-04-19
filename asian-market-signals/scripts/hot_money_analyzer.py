"""Asian hot-money / short-term flow sub-score.

Goal: capture the *short-term, institutional* flow regime — the kind that moves
TAIEX 0.5–1.5% intraday on big foreign-net-buy days, or pushes Nikkei when
JPY weakens past a key level.

Inputs:
  - **Foreign-institutional net flow** (TWSE three major institutional investors,
    JPX investor-category weekly stats). Free official endpoints below; if they
    fail or are unreachable, fall back to ETF flow proxies (EWT, EWJ AUM proxied
    by share count change on the underlying ETF) and a momentum proxy on the
    index using volume * close-vs-VWAP.
  - **FX**: USD/TWD, USD/JPY 1w / 1m change. TWD weakness is a textbook hot-money
    OUTflow signal for TAIEX; JPY weakness is mixed (positive for Nikkei
    earnings, but if it's "BoJ panic weakness" it's a negative regime signal).
  - **Volatility**: ^VIX, ^VXN as the global risk-on/-off backdrop.

Output: sub-score in [-100, +100].

Official endpoints (documented inline; not called by default to avoid CORS /
rate-limit issues during demos — wire these up in production):

  TWSE three major institutional investors (daily JSON):
    https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json
  JPX investor categories (weekly XLS):
    https://www.jpx.co.jp/markets/statistics-equities/investor-type/00-archives-01.html
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from fetch_market_data import fetch_all

# Per-index proxy ETFs whose volume * price acts as a flow proxy when
# official institutional data is unavailable.
INDEX_TO_PROXY = {
    "0050.TW": {"flow_etf": "0050.TW", "fx": "TWD=X", "regional_etf": "EWT"},
    "^TWII":   {"flow_etf": "0050.TW", "fx": "TWD=X", "regional_etf": "EWT"},
    "^N225":   {"flow_etf": "1321.T",  "fx": "JPY=X", "regional_etf": "EWJ"},
}


@dataclass
class FlowSubScore:
    ticker: str
    score: float
    foreign_flow_proxy_zscore: float
    fx_signal: float       # +ve = supportive, -ve = negative for index
    vol_regime: float      # +ve = risk-on, -ve = risk-off
    notes: list[str] = field(default_factory=list)


def _zscore(s: pd.Series, window: int = 20) -> float:
    s = s.dropna()
    if len(s) < window:
        return 0.0
    tail = s.tail(window)
    mu = tail.mean()
    sd = tail.std(ddof=0)
    if sd == 0 or pd.isna(sd):
        return 0.0
    return float((s.iloc[-1] - mu) / sd)


def _ret_pct(df: pd.DataFrame, lookback: int) -> float:
    s = df["Close"].dropna()
    if len(s) < lookback + 1:
        return 0.0
    return float(s.iloc[-1] / s.iloc[-lookback] - 1) * 100


def flow_proxy_score(df: pd.DataFrame) -> tuple[float, list[str]]:
    """Use ETF dollar-volume vs trailing 20d as a proxy for institutional flow,
    signed by the index direction on the same day. Returns (zscore, notes)."""
    if df is None or df.empty or len(df) < 25:
        return 0.0, ["proxy: insufficient history"]
    dollar_vol = (df["Close"] * df["Volume"]).rename("dv")
    z = _zscore(dollar_vol, window=20)
    last_ret = float(df["Close"].pct_change().iloc[-1]) if len(df) > 1 else 0.0
    signed = z * (1 if last_ret >= 0 else -1)
    notes = [f"dollar-vol z={z:+.2f}, last ret={last_ret*100:+.2f}% → signed {signed:+.2f}"]
    return signed, notes


def fx_score(ticker: str, frames: dict[str, pd.DataFrame]) -> tuple[float, list[str]]:
    info = INDEX_TO_PROXY[ticker]
    fx = frames.get(info["fx"])
    if fx is None or fx.empty:
        return 0.0, [f"fx: {info['fx']} unavailable"]
    r1w = _ret_pct(fx, 5)
    r1m = _ret_pct(fx, 21)
    # USD/TWD or USD/JPY UP = local currency DOWN.
    # TAIEX: TWD weakness is short-term NEGATIVE (foreign outflow signal).
    # Nikkei: JPY weakness is mildly POSITIVE for earnings, but extreme moves
    # (>3% in 1w) are RISK-OFF. Encode that.
    if ticker.endswith(".TW") or ticker == "^TWII":
        score = -(r1w * 6 + r1m * 2)
        notes = [f"USD/TWD 1w {r1w:+.2f}%, 1m {r1m:+.2f}% (TWD weak = foreign outflow)"]
    else:  # Nikkei
        baseline = (-r1w * 1.5) + (r1m * 1.0)  # mild + on weak yen
        if abs(r1w) > 3.0:
            baseline -= abs(r1w) * 4   # extreme moves are destabilising
            notes = [f"USD/JPY 1w {r1w:+.2f}% (extreme — destabilising)"]
        else:
            notes = [f"USD/JPY 1w {r1w:+.2f}%, 1m {r1m:+.2f}% (mild + for exporters)"]
        score = baseline
    return float(max(-100.0, min(100.0, score))), notes


def vol_regime_score(frames: dict[str, pd.DataFrame]) -> tuple[float, list[str]]:
    vix = frames.get("^VIX")
    vxn = frames.get("^VXN")
    pieces = []
    notes = []
    for name, df in (("VIX", vix), ("VXN", vxn)):
        if df is None or df.empty:
            continue
        last = float(df["Close"].iloc[-1])
        chg5 = float(df["Close"].iloc[-1] / df["Close"].iloc[-min(6, len(df))] - 1) * 100
        # level + 5d change. Low VIX + falling = +ve; high VIX + rising = -ve.
        level_score = (20.0 - last) * 2          # 20 is neutral
        change_score = -chg5 * 1.5
        s = level_score + change_score
        pieces.append(s)
        notes.append(f"{name}={last:.1f} (5d {chg5:+.1f}%) → {s:+.1f}")
    score = float(np.mean(pieces)) if pieces else 0.0
    return float(max(-100.0, min(100.0, score))), notes


def analyze(ticker: str, frames: dict[str, pd.DataFrame]) -> FlowSubScore:
    if ticker not in INDEX_TO_PROXY:
        raise ValueError(f"no flow proxy mapping for {ticker}")
    proxy_etf = frames.get(INDEX_TO_PROXY[ticker]["flow_etf"])
    flow_z, flow_notes = flow_proxy_score(proxy_etf)
    fx_s, fx_notes = fx_score(ticker, frames)
    vol_s, vol_notes = vol_regime_score(frames)

    # Convert z to ~[-100,+100] component.
    flow_component = float(max(-100.0, min(100.0, flow_z * 25)))
    score = 0.45 * flow_component + 0.35 * fx_s + 0.20 * vol_s
    return FlowSubScore(
        ticker=ticker,
        score=float(max(-100.0, min(100.0, score))),
        foreign_flow_proxy_zscore=round(flow_z, 2),
        fx_signal=round(fx_s, 1),
        vol_regime=round(vol_s, 1),
        notes=flow_notes + fx_notes + vol_notes,
    )


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--indices", nargs="+", default=["0050.TW", "^N225"])
    args = p.parse_args()

    fetched = fetch_all(indices=args.indices, include_ai=False, include_us=False,
                        include_fx=True, include_vol=True)
    # Also pull the 1321.T proxy for Nikkei flow if needed
    extra = ["1321.T"]
    extra_fetched = fetch_all(indices=extra, include_ai=False, include_us=False,
                              include_fx=False, include_vol=False)
    fetched.frames.update(extra_fetched.frames)

    out = []
    for tkr in args.indices:
        sub = analyze(tkr, fetched.frames)
        out.append({
            "ticker": sub.ticker,
            "score": round(sub.score, 1),
            "foreign_flow_proxy_z": sub.foreign_flow_proxy_zscore,
            "fx_signal": sub.fx_signal,
            "vol_regime": sub.vol_regime,
            "notes": sub.notes,
        })
    print(json.dumps({"results": out}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
