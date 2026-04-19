"""AI supply-chain impact sub-score.

The thesis: TAIEX and Nikkei are heavily exposed to the global AI hardware cycle.
A directional view on the index that ignores the AI chain (TSMC, Advantest,
Tokyo Electron, Hon Hai server ODM, etc.) is incomplete.

This module produces a sub-score in [-100, +100] per index that combines:
  1. Relative strength (RS) of the local AI basket vs the index over 1m / 3m.
     Positive RS = AI is leading the index = the AI cycle is supportive.
  2. Momentum of the US AI proxy (NVDA, SMH) — leading indicator (~1 week ahead).
  3. Optional shock: simulate "what if NVDA drops X% next week?" via --shock.

Per-name contribution is weighted by approximate revenue exposure to AI / DC
(see references/ai_supply_chain.md for sources). Weights are normalized inside
each market so they sum to 1.0.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass

import numpy as np
import pandas as pd

from fetch_market_data import (
    AI_BASKET_JP,
    AI_BASKET_TW,
    US_AI_PROXIES,
    fetch_all,
)

# Approx AI / data-center revenue exposure used as weights inside each basket.
# Source: company filings + sell-side estimates (2024). Tune per latest model.
AI_WEIGHTS_TW = {
    "2330.TW": 0.40,  # TSMC — HPC ~50% of rev
    "2317.TW": 0.18,  # Hon Hai — AI server assembly
    "2454.TW": 0.10,  # MediaTek — ASIC/edge AI
    "2382.TW": 0.10,  # Quanta — AI server
    "3231.TW": 0.07,  # Wistron — AI server
    "3711.TW": 0.07,  # ASE — advanced packaging (CoWoS adjacencies)
    "2308.TW": 0.05,  # Delta — DC power
    "3034.TW": 0.03,  # Novatek
}
AI_WEIGHTS_JP = {
    "8035.T": 0.25,   # Tokyo Electron
    "6857.T": 0.22,   # Advantest — HBM/AI test
    "6920.T": 0.15,   # Lasertec
    "6146.T": 0.10,   # Disco
    "4063.T": 0.10,   # Shin-Etsu Chem (wafers)
    "9984.T": 0.10,   # SoftBank Group (Arm)
    "6723.T": 0.05,   # Renesas
    "6758.T": 0.03,   # Sony
}
INDEX_TO_BASKET = {
    "0050.TW": (AI_BASKET_TW, AI_WEIGHTS_TW),
    "^TWII":   (AI_BASKET_TW, AI_WEIGHTS_TW),
    "^N225":   (AI_BASKET_JP, AI_WEIGHTS_JP),
}


@dataclass
class AISubScore:
    ticker: str
    score: float                    # in [-100, +100]
    rs_1m_pct: float                # AI basket - index, 1m
    rs_3m_pct: float                # AI basket - index, 3m
    us_ai_momentum_pct: float       # NVDA + SMH avg 1m return
    top_contributors: list[dict]    # top names driving rs_1m
    top_drags: list[dict]
    shock_applied: dict | None = None


def _ret_pct(df: pd.DataFrame, lookback_days: int) -> float | None:
    s = df["Close"].dropna()
    if len(s) < lookback_days + 2:
        return None
    return float(s.iloc[-1] / s.iloc[-lookback_days] - 1) * 100


def _basket_return(frames: dict[str, pd.DataFrame],
                   weights: dict[str, float],
                   lookback_days: int,
                   shock: dict[str, float] | None = None) -> tuple[float, list[dict]]:
    """Return (weighted_return_pct, per_name_list)."""
    total = sum(weights.values()) or 1.0
    contribs = []
    weighted = 0.0
    for tkr, w in weights.items():
        df = frames.get(tkr)
        if df is None or df.empty:
            continue
        r = _ret_pct(df, lookback_days)
        if r is None:
            continue
        if shock and tkr in shock:
            r += shock[tkr] * 100
        nw = w / total
        contrib = nw * r
        weighted += contrib
        contribs.append({"ticker": tkr, "weight": round(nw, 3),
                         "return_pct": round(r, 2),
                         "contribution_pct": round(contrib, 2)})
    return weighted, contribs


def _us_ai_momentum(frames: dict[str, pd.DataFrame],
                    shock: dict[str, float] | None = None) -> float:
    rets = []
    for tkr in US_AI_PROXIES:
        df = frames.get(tkr)
        if df is None or df.empty:
            continue
        r = _ret_pct(df, 21)  # ~1m
        if r is None:
            continue
        if shock and tkr in shock:
            r += shock[tkr] * 100
        rets.append(r)
    return float(np.mean(rets)) if rets else 0.0


def analyze(ticker: str,
            frames: dict[str, pd.DataFrame],
            shock: dict[str, float] | None = None) -> AISubScore:
    if ticker not in INDEX_TO_BASKET:
        raise ValueError(f"no AI basket mapping for {ticker}")
    basket, weights = INDEX_TO_BASKET[ticker]

    idx_df = frames.get(ticker)
    if idx_df is None or idx_df.empty:
        return AISubScore(ticker, 0.0, 0.0, 0.0, 0.0, [], [], shock)

    idx_1m = _ret_pct(idx_df, 21) or 0.0
    idx_3m = _ret_pct(idx_df, 63) or 0.0

    basket_1m, contribs_1m = _basket_return(frames, weights, 21, shock=shock)
    basket_3m, _ = _basket_return(frames, weights, 63, shock=shock)

    rs_1m = basket_1m - idx_1m
    rs_3m = basket_3m - idx_3m
    us_mom = _us_ai_momentum(frames, shock=shock)

    # Combine: 50% local RS (1m heavier than 3m), 50% US AI momentum.
    score = (0.35 * rs_1m * 8) + (0.15 * rs_3m * 4) + (0.50 * us_mom * 5)
    score = float(max(-100.0, min(100.0, score)))

    contribs_sorted = sorted(contribs_1m, key=lambda x: x["contribution_pct"], reverse=True)
    return AISubScore(
        ticker=ticker,
        score=score,
        rs_1m_pct=round(rs_1m, 2),
        rs_3m_pct=round(rs_3m, 2),
        us_ai_momentum_pct=round(us_mom, 2),
        top_contributors=contribs_sorted[:3],
        top_drags=contribs_sorted[-3:][::-1],
        shock_applied=shock,
    )


def parse_shock(spec: list[str] | None) -> dict[str, float] | None:
    if not spec:
        return None
    out: dict[str, float] = {}
    for item in spec:
        if "=" not in item:
            raise ValueError(f"shock must be TICKER=±0.NN, got {item!r}")
        k, v = item.split("=", 1)
        out[k.strip()] = float(v)
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--indices", nargs="+", default=["0050.TW", "^N225"])
    p.add_argument("--shock", nargs="*", default=None,
                   help="Apply pct shocks, e.g. NVDA=-0.15 2330.TW=-0.05")
    args = p.parse_args()
    shock = parse_shock(args.shock)

    fetched = fetch_all(indices=args.indices, include_ai=True, include_us=True,
                        include_fx=False, include_vol=False)
    out = []
    for tkr in args.indices:
        sub = analyze(tkr, fetched.frames, shock=shock)
        out.append({
            "ticker": sub.ticker,
            "score": round(sub.score, 1),
            "rs_1m_pct": sub.rs_1m_pct,
            "rs_3m_pct": sub.rs_3m_pct,
            "us_ai_momentum_pct": sub.us_ai_momentum_pct,
            "top_contributors": sub.top_contributors,
            "top_drags": sub.top_drags,
            "shock_applied": sub.shock_applied,
        })
    print(json.dumps({"results": out}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
