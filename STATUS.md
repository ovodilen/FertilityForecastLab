# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- NeuralTFR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- Long-run 2023–2100 scenario runner and reporting workflow are in place.
- **24 Python tests passed** in GitHub Actions. Latest CI: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402622066

## Historical ABM v0.2 backtest — complete

Completed run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52401164179

The data artifact contains WPP/empirical inputs, model forecasts, run hashes and the generated report. The evaluation uses 225 identical country-origin-year observations over five countries (CHN, IND, NGA, RUS, USA), 15-year forecast horizon, origins 1995/2000/2006.

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2867 | 0.3677 | 14.09% | 58.2% | 68.9% |

NeuralTFR leads the point metrics. ABM is close to BayesTFR by MAE but worse by sMAPE and has under-dispersed intervals. The country-paired tests have only five independent clusters and do not establish significant point-error differences after Holm correction. Full detail is in reports/pilot/v0.2-representative-agent-results.md.

The v0.1 aggregate-population ABM results are superseded and retained only as an audit baseline in reports/pilot/first-five-country-results.md.

## Long-run 2023–2100 experiment — in progress

Current workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402614000

The workflow has checked out pinned NeuralTFR and WPP2024 R package sources. In its latest run it has completed the checkouts, WPP download and is rebuilding the single-age panel. Earlier run 52401164010 reached the BayesTFR MCMC step, but no completed posterior diagnostics or 2100 forecasts have been published. The newest run remains the authoritative attempt.

Planned outputs are a full BayesTFR posterior through 2100 with Phase II/III diagnostics, a 20-replicate ABM run with WPP2024 Medium future mortality, and the recorded NeuralTFR direct forecast ending in 2038. The direct three-way comparison is limited to 2038; later years compare ABM and BayesTFR scenarios only.

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country diagnostic cohort is too small for global or strong inferential conclusions.
- Full-world backtests and 2100 scenario comparison have not yet been completed.
- The ABM's education, income, housing and reproductive-behaviour attributes still use latent priors rather than harmonized global microdata estimates.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented.
- ABM intervals still omit behavioural-parameter, data-vintage, migration and model-structure uncertainty.
- WPP2024 history is a current revised data vintage, not a fully archived real-time vintage backtest.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by full-country leakage-controlled backtests and independent behavioural calibration.
