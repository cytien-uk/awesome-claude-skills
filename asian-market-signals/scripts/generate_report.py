"""Orchestrator: produce a one-page Markdown signal report for a PM.

Usage:
    python generate_report.py --indices 0050.TW ^N225 --horizon tactical \
        --output report.md

Combines:
  - trend_analyzer (W/M/Q/Y)            weight 0.45
  - ai_chain_analyzer                   weight 0.30
  - hot_money_analyzer                  weight 0.25

Sub-weights are the "tactical" defaults; the horizon flag re-tilts them.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

import ai_chain_analyzer
import hot_money_analyzer
import trend_analyzer
from fetch_market_data import fetch_all

DEFAULT_WEIGHTS = {"trend": 0.45, "ai": 0.30, "flow": 0.25}
HORIZON_TILTS = {
    "short":     {"trend": 0.30, "ai": 0.25, "flow": 0.45},
    "tactical":  {"trend": 0.45, "ai": 0.30, "flow": 0.25},
    "strategic": {"trend": 0.55, "ai": 0.35, "flow": 0.10},
}

ACTION_BANDS = [
    (60.0, "Strong Buy",    "8–12% NAV"),
    (25.0, "Buy / Add",     "4–8% NAV"),
    (-25.0, "Hold",         "0–4% NAV"),
    (-60.0, "Reduce",       "0–2% NAV (or hedge)"),
    (-1e9, "Strong Reduce", "0% NAV (or short via ETF/futures)"),
]


def map_action(score: float) -> tuple[str, str]:
    for threshold, label, band in ACTION_BANDS:
        if score >= threshold:
            return label, band
    return "Strong Reduce", "0% NAV"


def run(indices: list[str], horizon: str, shock: dict[str, float] | None,
        asof: str | None) -> dict:
    fetched = fetch_all(indices=indices, include_ai=True, include_us=True,
                        include_fx=True, include_vol=True)
    # Add Nikkei ETF proxy for flow
    extra = fetch_all(indices=["1321.T"], include_ai=False, include_us=False,
                      include_fx=False, include_vol=False)
    fetched.frames.update(extra.frames)

    # If --asof given, truncate every frame at that date.
    if asof:
        cutoff = pd.Timestamp(asof)
        for k, df in list(fetched.frames.items()):
            fetched.frames[k] = df.loc[df.index <= cutoff]

    weights = HORIZON_TILTS.get(horizon, DEFAULT_WEIGHTS)
    out = {
        "asof": asof or dt.date.today().isoformat(),
        "horizon": horizon,
        "weights": weights,
        "stale": fetched.stale,
        "failed": fetched.failed,
        "indices": [],
    }

    for tkr in indices:
        df = fetched.frames.get(tkr)
        if df is None or df.empty:
            out["indices"].append({"ticker": tkr, "error": "no data"})
            continue
        trend = trend_analyzer.analyze(tkr, df, horizon=horizon)
        ai = ai_chain_analyzer.analyze(tkr, fetched.frames, shock=shock)
        flow = hot_money_analyzer.analyze(tkr, fetched.frames)
        composite = (
            weights["trend"] * trend.composite
            + weights["ai"] * ai.score
            + weights["flow"] * flow.score
        )
        composite = float(max(-100.0, min(100.0, composite)))
        action, band = map_action(composite)
        out["indices"].append({
            "ticker": tkr,
            "composite": round(composite, 1),
            "action": action,
            "size_band": band,
            "trend": trend.to_dict(),
            "ai": {
                "score": round(ai.score, 1),
                "rs_1m_pct": ai.rs_1m_pct,
                "rs_3m_pct": ai.rs_3m_pct,
                "us_ai_momentum_pct": ai.us_ai_momentum_pct,
                "top_contributors": ai.top_contributors,
                "top_drags": ai.top_drags,
                "shock_applied": ai.shock_applied,
            },
            "flow": {
                "score": round(flow.score, 1),
                "foreign_flow_proxy_z": flow.foreign_flow_proxy_zscore,
                "fx_signal": flow.fx_signal,
                "vol_regime": flow.vol_regime,
                "notes": flow.notes,
            },
        })
    return out


def render_markdown(report: dict) -> str:
    lines = []
    asof = report["asof"]
    horizon = report["horizon"]
    lines.append(f"# Asian Markets Signal — {asof} (Asia close)\n")
    lines.append(f"_Horizon: **{horizon}** · weights: trend={report['weights']['trend']:.2f}, "
                 f"ai={report['weights']['ai']:.2f}, flow={report['weights']['flow']:.2f}_\n")

    if report.get("stale"):
        lines.append(f"> ⚠️ **STALE DATA** for: {', '.join(report['stale'])}. Treat with caution.\n")
    if report.get("failed"):
        lines.append(f"> ❌ **MISSING DATA** for: {', '.join(report['failed'])}.\n")

    lines.append("## Headline\n")
    for r in report["indices"]:
        if "error" in r:
            lines.append(f"- **{r['ticker']}**: ERROR — {r['error']}")
            continue
        lines.append(f"- **{r['ticker']}**: {r['action']} ({r['composite']:+.0f})  "
                     f"→ suggested {r['size_band']}")
    lines.append("")

    lines.append("## Sub-scores\n")
    lines.append("| Index | Trend (W/M/Q/Y) | AI chain | Hot money | Composite |")
    lines.append("| --- | --- | --- | --- | --- |")
    for r in report["indices"]:
        if "error" in r:
            continue
        t = r["trend"]
        align = t["alignment"]
        lines.append(f"| {r['ticker']} | {t['composite']:+.0f} ({align}) | "
                     f"{r['ai']['score']:+.0f} | {r['flow']['score']:+.0f} | "
                     f"**{r['composite']:+.0f}** |")
    lines.append("")

    lines.append("## Rationale\n")
    for r in report["indices"]:
        if "error" in r:
            continue
        lines.append(f"### {r['ticker']}")
        t = r["trend"]
        lines.append(f"- **Trend (W/M/Q/Y = {t['alignment']})**: weekly SMA spread "
                     f"{t['weekly']['detail'].get('sma4_vs_sma13_pct', 'n/a')}%, "
                     f"monthly SMA spread {t['monthly']['detail'].get('sma3_vs_sma12_pct', 'n/a')}%, "
                     f"YoY {t['yearly']['detail'].get('yoy_return_pct', 'n/a')}%.")
        ai = r["ai"]
        contrib = ", ".join(f"{c['ticker']} ({c['contribution_pct']:+.1f}%)"
                            for c in ai["top_contributors"][:3])
        drags = ", ".join(f"{c['ticker']} ({c['contribution_pct']:+.1f}%)"
                          for c in ai["top_drags"][:3])
        lines.append(f"- **AI chain (RS 1m {ai['rs_1m_pct']:+.1f}%, US AI mom "
                     f"{ai['us_ai_momentum_pct']:+.1f}%)**: leaders → {contrib or 'n/a'}; "
                     f"drags → {drags or 'n/a'}.")
        if ai.get("shock_applied"):
            lines.append(f"  - _Shock applied_: {ai['shock_applied']}")
        flow = r["flow"]
        lines.append(f"- **Hot money** (flow z={flow['foreign_flow_proxy_z']:+.2f}, "
                     f"FX={flow['fx_signal']:+.0f}, vol regime={flow['vol_regime']:+.0f}): "
                     + "; ".join(flow["notes"][:3]) + ".")
        lines.append("")

    lines.append("## Risks / what would flip the signal\n")
    lines.append("- A weekly close through the 4w/13w SMA cross flips the weekly trend bucket.")
    lines.append("- NVDA / SMH down >5% in a week typically drags the AI sub-score by 15–25 pts.")
    lines.append("- USD/TWD or USD/JPY breakouts (>3% in a week) flip the FX signal sign.")
    lines.append("- Event windows: BoJ, CBC, FOMC, NVDA earnings, MSCI rebalance — narrow size.")
    lines.append("")

    lines.append("## Data freshness\n")
    lines.append(f"- Pulled at run-time via yfinance. As-of: {asof}.")
    if report.get("stale"):
        lines.append(f"- Stale tickers (cache fallback): {', '.join(report['stale'])}.")
    return "\n".join(lines) + "\n"


def parse_shock(spec: list[str] | None) -> dict[str, float] | None:
    if not spec:
        return None
    out = {}
    for item in spec:
        k, v = item.split("=", 1)
        out[k.strip()] = float(v)
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--indices", nargs="+", default=["0050.TW", "^N225"])
    p.add_argument("--horizon", default="tactical",
                   choices=list(HORIZON_TILTS))
    p.add_argument("--asof", default=None, help="Truncate data to this date (YYYY-MM-DD)")
    p.add_argument("--shock", nargs="*", default=None,
                   help="What-if shocks, e.g. NVDA=-0.15 2330.TW=-0.05")
    p.add_argument("--output", default=None,
                   help="Write Markdown report here; otherwise stdout")
    p.add_argument("--json", action="store_true", help="Also emit JSON to stdout")
    args = p.parse_args()

    shock = parse_shock(args.shock)
    report = run(args.indices, args.horizon, shock, args.asof)
    md = render_markdown(report)
    if args.output:
        Path(args.output).write_text(md)
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(md)
    if args.json:
        sys.stdout.write("\n\n```json\n")
        sys.stdout.write(json.dumps(report, indent=2, default=str))
        sys.stdout.write("\n```\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
