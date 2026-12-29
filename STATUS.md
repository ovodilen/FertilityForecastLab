# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- NeuralTFR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- IHME GBD 2021 Reference TFR importer reads the pinned upstream file without copying it into this repository; the real-data validation mapped all **204 WPP ISO3 areas** and imported 16,116 country-years for 2022–2100 from origin 2021. Only published 95% bounds are used; no 80% interval is inferred.
- Four-method long-run aggregation compares ABM, NeuralTFR, BayesTFR and IHME GBD on the common cohort through 2038, then ABM/BayesTFR/GBD through 2100. Country-year IHME rows remain out of public artifacts under IHME terms.
- Full-country report generator and workflow are implemented; WPP frames are now partitioned once by ISO3 to avoid repeated scans of the 3.6-million-row panel.
- **48 Python tests passed** on the current main code: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52550337584. IHME source validation: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52546691538.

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

Current workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52550337684

The main-branch run has checked out pinned NeuralTFR inputs and downloaded WPP2024. The official single-age panel is being prepared for the common cohort backtest of ABM v0.2, NeuralTFR and BayesTFR at historical origins 1995/2000/2006. IHME GBD is deliberately excluded from those old origins because its forecast origin is 2021; using its retrospective data there would leak information from the future. No new full-country performance scores are available yet.

## Four-method long-run scenario — in progress

Current corrected workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52550337726

The pipeline now reads four direct/modelled paths: ABM and BayesTFR from origin 2023, published NeuralTFR from origin 2023 through 2038, and IHME GBD 2021 Reference from origin 2021 through 2100. The four-way calendar-year comparison covers 2024–2038 on the exact common country cohort. It is not a same-origin backtest because GBD uses a two-year-earlier information cutoff. From 2039–2100 the report compares ABM, BayesTFR and GBD only; NeuralTFR is not extrapolated.

IHME source validation completed successfully: 204 ISO3 areas, 16,116 country-years and 2022–2100 forecast coverage. The corrected long-run run is preparing WPP2024 inputs before the full BayesTFR posterior. **No completed aggregate four-model milestone table or 2100 scenario comparison is published yet.**

The report will include common-country cohort sizes, WPP female-exposure-weighted summaries, country-mean/median point estimates, pairwise scenario divergence and model-specific uncertainty bounds. IHME provides only 95% uncertainty intervals; its raw source file and country-year forecast rows are excluded from public artifacts under IHME terms.

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country diagnostic cohort is too small for global or strong inferential conclusions.
- Full-country backtest and the four-method 2100 scenario comparison have not yet completed.
- The ABM's education, income, housing and reproductive-behaviour attributes still use latent priors rather than harmonized global microdata estimates.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented.
- ABM intervals still omit behavioural-parameter, data-vintage, migration and model-structure uncertainty.
- WPP2024 history is a current revised data vintage, not a fully archived real-time vintage backtest.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by full-country leakage-controlled backtests and independent behavioural calibration.
