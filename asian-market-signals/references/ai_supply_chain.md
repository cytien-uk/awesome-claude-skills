# AI Supply Chain Basket (TW + JP)

The AI sub-score is computed against per-market baskets. Weights approximate **AI / data-center revenue exposure** (company filings + sell-side estimates, 2024). Re-tune at least quarterly.

## Taiwan (used for `0050.TW` and `^TWII`)

| Ticker     | Name             | Role in AI chain                              | Weight |
| ---------- | ---------------- | --------------------------------------------- | -----: |
| `2330.TW`  | TSMC             | Foundry — N3/N4/N5; CoWoS advanced packaging  |   0.40 |
| `2317.TW`  | Hon Hai (Foxconn)| AI server assembly / system integration       |   0.18 |
| `2454.TW`  | MediaTek         | Custom ASIC / edge AI                         |   0.10 |
| `2382.TW`  | Quanta           | AI server ODM (NVIDIA HGX/DGX)                |   0.10 |
| `3231.TW`  | Wistron          | AI server ODM (NVIDIA HGX baseboards)         |   0.07 |
| `3711.TW`  | ASE              | OSAT — advanced packaging adjacencies         |   0.07 |
| `2308.TW`  | Delta Electronics| Power supplies for AI data centers            |   0.05 |
| `3034.TW`  | Novatek          | Display driver IC, edge inference             |   0.03 |

**Concentration warning**: TSMC is ~40% of the basket *and* ~30–50% of the TAIEX free-float weight. The AI sub-score and the index trend are not independent for TWSE — flag to the PM.

## Japan (used for `^N225`)

| Ticker    | Name             | Role in AI chain                              | Weight |
| --------- | ---------------- | --------------------------------------------- | -----: |
| `8035.T`  | Tokyo Electron   | WFE — etch, deposition for advanced nodes     |   0.25 |
| `6857.T`  | Advantest        | HBM / SoC test (key NVIDIA AI chip tester)    |   0.22 |
| `6920.T`  | Lasertec         | EUV mask inspection (~monopoly)               |   0.15 |
| `6146.T`  | Disco            | Wafer dicing / grinding (CoWoS volumes)       |   0.10 |
| `4063.T`  | Shin-Etsu Chem   | Silicon wafers (300mm)                        |   0.10 |
| `9984.T`  | SoftBank Group   | Arm Holdings exposure                         |   0.10 |
| `6723.T`  | Renesas          | Auto / industrial AI MCUs                     |   0.05 |
| `6758.T`  | Sony             | CMOS image sensors, edge AI                   |   0.03 |

## US AI proxies (leading indicator, ~1 week ahead)

| Ticker | Name        | Why                                                          |
| ------ | ----------- | ------------------------------------------------------------ |
| `NVDA` | NVIDIA      | Dominant AI accelerator — single-name driver of TSMC, AVGO   |
| `SMH`  | VanEck Semi | Sector breadth — catches AMD, AVGO, MU, TXN moves            |
| `QQQ`  | Nasdaq 100  | Risk-on/-off proxy for the broader AI / megacap complex      |

## How to update

1. Each quarter, update the `AI_WEIGHTS_TW` / `AI_WEIGHTS_JP` dicts in `scripts/ai_chain_analyzer.py`.
2. Sources for revenue mix:
   - TSMC quarterly results (HPC % of revenue)
   - Advantest quarterly results (SoC tester for HBM mix)
   - Tokyo Electron / Lasertec investor day decks
3. If a name is added/removed, also update `AI_BASKET_TW` / `AI_BASKET_JP` in `scripts/fetch_market_data.py`.

## Cross-references for due diligence

- TSMC monthly revenue release — typically 10th of each month.
- SEMI Equipment Billings — monthly, ~6 weeks lagged.
- NVIDIA quarterly earnings — typically late Feb / May / Aug / Nov.
- TWSE AI-themed ETFs (00757, 00891, 00940) — flow proxies.
