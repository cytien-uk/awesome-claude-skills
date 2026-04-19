---
name: asian-market-signals
description: Generates trading signals for Taiwan 50 (0050.TW / TAIEX) and Nikkei 225 (^N225) for active fund managers. Combines weekly/monthly/quarterly/yearly trend analysis, AI supply-chain impact (TSMC, Advantest, Tokyo Electron, etc.), and short-term Asian hot-money flows (foreign institutional flows, FX, Asian VIX). This skill should be used when a portfolio manager or analyst asks for a Taiwan/Japan equity index signal, position sizing guidance, or an AI-chain-aware view on TWSE / TSE.
---

# Asian Market Signal Generator

This skill produces a structured, multi-factor signal for the **Taiwan 50 (0050.TW / TAIEX)** and **Nikkei 225 (^N225)** indices to help an active fund manager size and time positions. It blends three independent signal layers:

1. **Multi-timeframe trend** — weekly, monthly, quarterly, and yearly directional bias.
2. **AI supply-chain impact** — relative strength of the AI semiconductor / hardware basket vs the index, and US AI proxies (NVDA, SOXX) as the leading driver.
3. **Asian hot money** — short-term institutional positioning via foreign net buy/sell, ETF flows, FX (USD/TWD, USD/JPY), and Asian volatility proxies.

The output is a single composite score per index, mapped to a position-sizing recommendation (Strong Buy → Strong Reduce), with a one-page report for the PM.

## When to Use This Skill

- Generating a weekly or daily trading signal for TAIEX / 0050.TW or Nikkei 225.
- Deciding whether to add, hold, or trim an existing position in Taiwan or Japan equities.
- Stress-testing an AI-tilted Asia portfolio against changes in the AI hardware cycle.
- Monitoring foreign institutional flows ahead of MSCI / FTSE rebalances or BoJ / CBC meetings.
- Building a recurring (e.g. Monday morning) PM dashboard that aggregates signals across the two markets.

## What This Skill Does

1. **Fetches market data** for the two indices, the AI supply-chain basket, FX, and US AI proxies via `yfinance`.
2. **Computes a multi-timeframe trend score** (W/M/Q/Y) using SMA crossovers, MACD, ADX, and rolling-return percentile.
3. **Quantifies AI supply-chain impact** via relative strength of an AI basket vs the index and beta-adjusted US AI proxy momentum.
4. **Estimates Asian hot-money flow** using foreign-institutional net-buy proxies (TWSE three major institutional investors / JPX investor categories), ETF AUM proxies, and FX / Asian VIX deltas.
5. **Generates a composite signal** in the range [-100, +100] per index, mapped to a 5-bucket recommendation.
6. **Outputs a one-page report** with sub-scores, rationale, suggested position weight, stop-loss, and time horizon.

## How to Use

### Quickstart

```
Generate today's Asian market signal for Taiwan 50 and Nikkei 225.
```

Claude will run `scripts/generate_report.py` and return a Markdown report.

### Custom horizon / portfolio context

```
Run the asian-market-signals skill. Our current book is 6% in 0050.TW and
4% in EWJ; max single-country gross is 12%. Horizon is 3 months. Be cautious
on AI exposure — we already hold 5% NVDA.
```

Claude will:
- Run the data pipeline.
- Penalize the AI sub-score because the book is already AI-heavy.
- Cap the position recommendation at the firm's gross limit.
- Suggest entry/exit triggers tied to weekly trend flips.

### Backtest / what-if

```
What would the signal have said on 2024-08-05 (Nikkei circuit breaker day)?
```

Claude will rerun the pipeline with `--asof 2024-08-05` and explain which sub-signal drove the call.

## Instructions

When invoked, follow this workflow.

### 1. Confirm scope and constraints

Before running anything, confirm or assume sensible defaults for:

- **Universe**: Taiwan 50 (`0050.TW`) and/or TAIEX (`^TWII`); Nikkei 225 (`^N225`). Default: both.
- **Horizon**: Short (≤2w), Tactical (1–3m), Strategic (6–12m). Default: Tactical.
- **Portfolio context**: existing book exposure, gross/net limits, factor tilts (especially AI).
- **As-of date**: default = today (Asia close).

If the PM has not given context, run with defaults and call out the assumptions in the report.

### 2. Run the data + signal pipeline

Use the bundled scripts in this order. They are deterministic and safe to re-run.

```bash
cd asian-market-signals
pip install -r scripts/requirements.txt    # one-time
python scripts/generate_report.py \
    --indices 0050.TW ^N225 \
    --horizon tactical \
    --output report.md
```

`generate_report.py` is the orchestrator. It internally calls:

- `scripts/fetch_market_data.py` — pulls OHLCV for indices, AI basket, FX, VIX proxies.
- `scripts/trend_analyzer.py` — computes the W / M / Q / Y trend sub-scores.
- `scripts/ai_chain_analyzer.py` — computes the AI supply-chain sub-score.
- `scripts/hot_money_analyzer.py` — computes the short-term flow sub-score.

If `yfinance` calls fail (rate-limit, no internet), the orchestrator falls back to cached CSVs in `scripts/cache/` and clearly marks the report as `STALE DATA`. **Never silently report stale numbers.**

### 3. Interpret the composite score

The composite score per index is a weighted sum of three sub-scores, each in [-100, +100]:

| Sub-signal           | Weight | What it captures                                        |
| -------------------- | -----: | ------------------------------------------------------- |
| Multi-timeframe trend |  0.45 | W/M/Q/Y directional alignment                           |
| AI supply chain      |  0.30 | AI basket leadership vs index, US AI proxy momentum     |
| Hot-money / flow     |  0.25 | Foreign net buys, FX, ETF AUM, Asian vol                |

Default weights live in `references/methodology.md` and may be adjusted by horizon (short-term tilts towards flow, strategic tilts towards trend).

Map composite → action:

| Composite      | Recommendation | Suggested band of NAV (single index) |
| -------------- | -------------- | ------------------------------------ |
| `> +60`        | Strong Buy     | 8–12%                                |
| `+25 to +60`   | Buy / Add      | 4–8%                                 |
| `−25 to +25`   | Hold           | 0–4%                                 |
| `−60 to −25`   | Reduce         | 0–2% (or hedge)                      |
| `< −60`        | Strong Reduce  | 0% (or short via ETF / futures)      |

Adjust within the band based on portfolio context (existing exposure, factor overlap, max single-country gross). See `references/position_management.md` for the full playbook.

### 4. Produce the PM report

The report is a single Markdown page with this structure (template enforced by `generate_report.py`):

```markdown
# Asian Markets Signal — {as-of date, Asia close}

## Headline
- **0050.TW**: BUY (+42)  → suggested 6% NAV, stop −7%, horizon 3m
- **^N225**:   HOLD (+11) → suggested 3% NAV, no add until weekly trend confirms

## Sub-scores
| Index    | Trend (W/M/Q/Y) | AI chain | Hot money | Composite |
| -------- | --------------- | -------- | --------- | --------- |
| 0050.TW  | +55 (+/+/+/0)   | +38      | +20       | +42       |
| ^N225    | +12 (+/0/+/−)   | +28      | −15       | +11       |

## Rationale
{2–4 bullet "why now" points per index}

## Risks / what would flip the signal
- {Concrete triggers, e.g. "weekly close below 0050.TW 4w SMA"}
- {Macro events: BoJ meeting, CBC meeting, MSCI rebalance, NVDA earnings}

## Data freshness
- Prices: {timestamp}
- Foreign-institutional flow (TWSE / JPX): {timestamp, may lag 1d}
```

### 5. Caveats the PM must see

Always include in the report when relevant:

- **Flow data lag**: TWSE three-major-institutional-investor data is T+0 close-of-day; JPX investor-category data is **weekly, T+8**. Treat JP flow as a slower signal.
- **AI concentration risk**: TSMC alone is ~50% of TAIEX market cap. The AI sub-score and the index trend are not independent — flag this.
- **FX overlay**: A "Buy ^N225" call is implicitly long JPY exposure unless hedged. State the unhedged vs hedged P&L sensitivity.
- **Liquidity / event risk**: Around BoJ, CBC, FOMC, NVDA earnings, MSCI rebalance — narrow the position size or wait.

## Examples

### Example 1: Routine Monday morning signal

**PM**: "Run the weekly Asian signal."

**Claude**:
1. Runs `generate_report.py` with default params.
2. Returns the report; highlights that Nikkei trend flipped from + to 0 on the weekly chart and JPY is bid → trims Nikkei suggestion to Hold.

### Example 2: AI cycle stress test

**PM**: "What if NVDA drops 15% next week — what does the signal say for TAIEX?"

**Claude**:
1. Runs the pipeline as-of today.
2. Re-runs `ai_chain_analyzer.py --shock NVDA=-0.15` (the script supports a shock flag).
3. Reports the delta to the AI sub-score and the new composite, plus which TW names (TSMC, Hon Hai, Quanta) drive the drawdown.

### Example 3: Position adjustment with portfolio context

**PM**: "I'm at 9% in 0050.TW already, max country gross is 10%. Should I add?"

**Claude**:
1. Runs the pipeline.
2. Even if composite is +70 (Strong Buy), caps the suggestion at +1% (to 10% gross).
3. Suggests rotating within the AI chain (e.g. trim TSMC ADR, add MediaTek) instead of adding more index, with rationale.

## References

Load these on demand (keep out of the main context until needed):

- `references/ai_supply_chain.md` — constituents and weights of the AI basket for TW and JP, plus mapping to NVDA / AMD / Broadcom demand.
- `references/methodology.md` — exact formulas for each sub-score, default weights, horizon adjustments.
- `references/position_management.md` — full position-sizing playbook, stop-loss rules, event-risk overlay.

## Tips for Best Results

- **Run before Asia open** (Tokyo: 09:00 JST, Taipei: 09:00 TPE). Foreign-institutional data from the prior session is available by ~07:30 TPE.
- **Always state the horizon** — the same composite means different sizing at 2w vs 12m.
- **Re-run after major US sessions** if NVDA / SOXX moved more than ±3% — the AI sub-score can flip the call.
- **Don't trade off the headline alone** — the rationale and risks section often carries the actionable nuance.

## Limitations

- Free `yfinance` data is delayed and occasionally has gaps; for production use, plug in a paid feed in `fetch_market_data.py`.
- Foreign-institutional flow is approximated. For precise figures, swap in the official TWSE / JPX endpoints in `hot_money_analyzer.py` (URLs documented inline).
- This is a **signal** tool, not an execution tool. It will not place orders.
