# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- NeuralTFR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- Full-country report generator and workflow are implemented; WPP frames are now partitioned once by ISO3 to avoid repeated scans of the 3.6-million-row panel.
- **24 Python tests passed** on the optimized code: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52403568270

## Historical ABM v0.2 pilot — complete

Run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402605980

The data artifact contains WPP/empirical inputs, model forecasts, run hashes and the generated report. The evaluation uses 225 identical country-origin-year observations over five countries (CHN, IND, NGA, RUS, USA), 15-year forecast horizon, origins 1995/2000/2006.

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2867 | 0.3677 | 14.09% | 58.2% | 68.9% |

NeuralTFR leads the point metrics. ABM is close to BayesTFR by MAE but worse by sMAPE and has under-dispersed intervals. The country-paired tests have only five independent clusters and do not establish significant point-error differences after Holm correction. Full detail is in reports/pilot/v0.2-representative-agent-results.md.

The v0.1 aggregate-population ABM results are superseded and retained only as an audit baseline in reports/pilot/first-five-country-results.md.

## Full-country historical backtest — in progress

Current workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52403568404

The run has checked out pinned NeuralTFR inputs and built the official WPP2024 single-age panel and empirical TFR input. It has imported the recorded NeuralTFR/BayesTFR forecasts and is running ABM v0.2 for all WPP territories with sufficient observed history. The ABM runner now partitions the WPP and observed panels by ISO3 once instead of repeatedly scanning the full 3.6-million-row table. No global performance scores are available yet.

## Long-run 2023–2100 experiment — in progress

Current workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402614000

The long-run workflow has successfully prepared WPP single-age inputs, the empirical TFR panel and the BayesTFR annual input through 2023. It checked out the pinned WPP2024 R data package and installed the R/BayesTFR dependencies. The active step is the full BayesTFR posterior to 2100. **No completed posterior diagnostics or final 2100 scenario quantiles have been published yet.**

Planned outputs are a full BayesTFR posterior through 2100 with Phase II/III diagnostics, a 20-replicate ABM run with WPP2024 Medium future mortality, and the recorded NeuralTFR direct forecast ending in 2038. The direct three-way comparison is limited to 2038; later years compare ABM and BayesTFR scenarios only.

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country diagnostic cohort is too small for global or strong inferential conclusions.
- Full-country backtest and 2100 scenario comparison have not yet completed.
- The ABM's education, income, housing and reproductive-behaviour attributes still use latent priors rather than harmonized global microdata estimates.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented.
- ABM intervals still omit behavioural-parameter, data-vintage, migration and model-structure uncertainty.
- WPP2024 history is a current revised data vintage, not a fully archived real-time vintage backtest.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by full-country leakage-controlled backtests and independent behavioural calibration.
