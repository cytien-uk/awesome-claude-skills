# Position Management Playbook

How to translate a composite signal into an actual book entry.

## 1. Start from the suggested band

| Composite      | Action         | Suggested band of NAV (single index) |
| -------------- | -------------- | ------------------------------------ |
| `> +60`        | Strong Buy     | 8–12%                                |
| `+25 to +60`   | Buy / Add      | 4–8%                                 |
| `−25 to +25`   | Hold           | 0–4%                                 |
| `−60 to −25`   | Reduce         | 0–2% (or hedge)                      |
| `< −60`        | Strong Reduce  | 0% (or short via ETF / futures)      |

## 2. Narrow within the band using context

Apply the following adjustments **before** placing the order:

| Context                                        | Adjustment                                            |
| ---------------------------------------------- | ----------------------------------------------------- |
| Existing book is already AI-heavy (e.g. NVDA, SMH > 8% NAV) | Cap AI sub-score at 0; pick the lower half of the band. |
| Book is light on Asia (< 3% combined)          | Take the upper half of the band on Buy signals.       |
| Single-country gross limit reached             | Cap incremental size at the limit; rotate within the AI chain. |
| FX is unhedged                                 | Carve out 25–50% of the suggestion as the FX overlay; size the equity leg accordingly. |
| Within 5 trading days of a major event (BoJ, CBC, FOMC, NVDA earnings, MSCI rebalance) | Halve the suggested size; wait for post-event re-run. |
| Liquidity-constrained name in the book         | Don't add via single stocks; use the ETF (0050.TW, 1321.T or EWJ).|

## 3. Set the stop-loss

- **Strong Buy / Buy**: stop at the prior weekly swing low, or `−7%` from entry, whichever is tighter.
- **Hold**: no add. If existing position drawdown > `−5%` and weekly trend has flipped to `0` or `−`, trim by 1/3.
- **Reduce / Strong Reduce**: exit in 2 tranches (intraday + next-day open). For shorts via futures, use `+5%` hard stop given Asia gap risk.

## 4. Time horizon by signal source

| Driver of the call         | Re-evaluate every  |
| -------------------------- | ------------------ |
| Hot-money sub-score        | 5 trading days     |
| AI sub-score               | 10 trading days, or after NVDA earnings |
| Trend sub-score (tactical) | weekly close       |
| Trend sub-score (strategic)| monthly close      |

## 5. Hedging notes

- **TAIEX**: most liquid hedges are 0050 inverse ETF (`00632R.TW`) and TAIEX futures (TX). For dollar-based PMs, EWT puts work but with material slippage.
- **Nikkei**: TOPIX futures, Nikkei 225 mini futures, or 1357.T (inverse). Pair with USD/JPY hedge if signal is FX-driven (FX score is a meaningful share of the composite).

## 6. Rotation inside the AI chain

When the composite is positive but capped by gross limits, prefer rotation:

- **TSMC heavy already** → add Hon Hai / Quanta (server ODMs), MediaTek (ASIC).
- **Tokyo Electron / Lasertec heavy** → add Disco (CoWoS volumes), Shin-Etsu (wafer pricing).
- **Drag side**: trim names where the AI sub-score "top drag" list shows < `-3%` 1m attribution for two consecutive runs.

## 7. Reporting cadence

- **Daily** (07:30 TPE / 08:00 JST) — re-run during major event weeks.
- **Weekly** (Monday open) — full report; review composite shifts > 15 pts vs prior week.
- **Monthly** — review weight tilts, AI basket constituents, and band thresholds against realised P&L.
