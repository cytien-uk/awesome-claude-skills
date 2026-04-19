# Signal Methodology

This document defines exactly how each sub-score is computed. Reference it when the PM asks "where did this number come from?".

All sub-scores are clipped to `[-100, +100]`. The composite is a weighted sum.

## 1. Multi-timeframe trend (`trend_analyzer.py`)

For each index we resample daily closes to weekly (Friday close), monthly (month-end), quarterly, and yearly bars and compute one score per timeframe.

| Timeframe | Inputs                                      | Score formula (pre-clip)                        |
| --------- | ------------------------------------------- | ----------------------------------------------- |
| Weekly    | 4w SMA vs 13w SMA, weekly MACD histogram     | `cross_pct * 6 + macd_hist_norm * 2`            |
| Monthly   | 3m SMA vs 12m SMA, 6m RSI on monthly bars    | `cross_pct * 5 + (rsi-50)*2 * 0.5`              |
| Quarterly | 4q SMA vs 8q SMA, QoQ return                 | `cross_pct * 4 + qoq_pct * 1.5`                 |
| Yearly    | Position in 5y range, YoY, 200d SMA slope    | `(pct_in_range-0.5)*100 + yoy + slope_1m*5`     |

Direction labels:
- `+` if score `> +15`
- `−` if score `< −15`
- `0` otherwise

Composite trend score = weighted sum across the four timeframes, with weights set by the **horizon** flag:

| Horizon    | W    | M    | Q    | Y    |
| ---------- | ---- | ---- | ---- | ---- |
| short      | 0.55 | 0.30 | 0.10 | 0.05 |
| tactical   | 0.30 | 0.30 | 0.25 | 0.15 |
| strategic  | 0.10 | 0.25 | 0.30 | 0.35 |

## 2. AI supply-chain impact (`ai_chain_analyzer.py`)

Per-index AI basket and exposure weights are defined in `ai_supply_chain.md`. The score combines:

- `RS_1m` = (weighted basket 21d return) − (index 21d return)
- `RS_3m` = (weighted basket 63d return) − (index 63d return)
- `US_AI_mom` = mean 21d return of [NVDA, SMH, QQQ]

Score (pre-clip):
```
score = 0.35 * RS_1m * 8
      + 0.15 * RS_3m * 4
      + 0.50 * US_AI_mom * 5
```

The `--shock TICKER=±0.NN` flag adds an additional pct return to the named ticker before the weighted aggregation, simulating "what if NVDA drops 15% next week?".

The report shows the top 3 contributors and top 3 drags from the basket so the PM can rotate inside the chain instead of resizing the index.

## 3. Hot money / short-term flow (`hot_money_analyzer.py`)

Three components:

1. **Foreign-flow proxy z-score** — dollar volume on the proxy ETF (`0050.TW` for TWSE, `1321.T` for Nikkei) standardised over a 20-day window, signed by the same-day index direction. Converted to a `[-100, +100]` component via `z * 25` and clipped.
2. **FX signal** —
   - **TWSE**: `−(USD/TWD 1w * 6 + USD/TWD 1m * 2)`. TWD weakness (USD/TWD up) is a textbook foreign outflow signal.
   - **Nikkei**: mild + on weak yen (`-r1w * 1.5 + r1m * 1.0`), but a 1w move > ±3% is treated as destabilising (subtract `|r1w| * 4`). Captures the "BoJ panic" regime that hammered Nikkei on 2024-08-05.
3. **Volatility regime** — for VIX and VXN, score `= (20 − level) * 2 + (−5d_change_pct * 1.5)`; averaged.

Combined: `0.45 * flow + 0.35 * fx + 0.20 * vol`, clipped to `[-100, +100]`.

Production swap-ins (free official endpoints, not enabled by default):
- TWSE three major institutional investors: `https://www.twse.com.tw/rwd/zh/fund/BFI82U?response=json`
- JPX investor categories: `https://www.jpx.co.jp/markets/statistics-equities/investor-type/00-archives-01.html`

## 4. Composite + action band

Composite = weighted sum of (trend, ai, flow) sub-scores. Default weights are tilted by horizon:

| Horizon    | trend | ai   | flow |
| ---------- | ----- | ---- | ---- |
| short      | 0.30  | 0.25 | 0.45 |
| tactical   | 0.45  | 0.30 | 0.25 |
| strategic  | 0.55  | 0.35 | 0.10 |

Action mapping:

| Composite      | Action         | Suggested NAV band              |
| -------------- | -------------- | ------------------------------- |
| `> +60`        | Strong Buy     | 8–12% NAV                       |
| `+25 to +60`   | Buy / Add      | 4–8% NAV                        |
| `−25 to +25`   | Hold           | 0–4% NAV                        |
| `−60 to −25`   | Reduce         | 0–2% NAV (or hedge)             |
| `< −60`        | Strong Reduce  | 0% NAV (or short via ETF/futures)|

The PM should narrow within the band based on portfolio context (see `position_management.md`).
