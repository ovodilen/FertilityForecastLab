# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- NeuralTFR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- The WPP2024 latest-release benchmark records every observed country-year, each model's forecast availability and the reason a cell is excluded from the three-model common cohort.
- Full-country report generator and workflow are implemented; WPP frames are now partitioned once by ISO3 to avoid repeated scans of the 3.6-million-row panel.
- **60 Python tests passed** on `main` commit `1784785`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52605181233
- The global benchmark now fails closed unless all three models (ABM-reconstruction, NeuralTFR and BayesTFR), all three origins (1995, 2000, 2006), and at least one common observed country-origin-year cell per origin survive the final observed-outcome intersection.
- Local-only NES/RusFMD importer added; it validates and normalizes locally downloaded fertility/mortality TXT files, preserves region/sex codes, and keeps observations out of Git under the provider's data-use restrictions. Real NES files have not yet been imported or validated in CI.

## Historical ABM v0.2 pilot — complete

Run on `main`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369485

The data artifact contains WPP/empirical inputs, model forecasts, run hashes and the generated report. The evaluation uses 225 identical country-origin-year observations over five countries (CHN, IND, NGA, RUS, USA), 15-year forecast horizon, origins 1995/2000/2006.

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2867 | 0.3677 | 14.09% | 58.2% | 68.9% |

NeuralTFR leads the point metrics. ABM is close to BayesTFR by MAE but worse by sMAPE and has under-dispersed intervals. The country-paired tests have only five independent clusters and do not establish significant point-error differences after Holm correction. Full detail is in reports/pilot/v0.2-representative-agent-results.md.

The v0.1 aggregate-population ABM results are superseded and retained only as an audit baseline in reports/pilot/first-five-country-results.md.

## Russia fertility-source sensitivity, 2024–2036 — complete

Run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52598199418

Four ABM v0.2 runs share origin 2023, WPP2024 exposure and Medium mortality, seed `20261229`, 32 agents per age and 200 replicates. The variants are the legacy WPP+empirical baseline, native WPP2024 ASFR, native HSE RFD ASFR, and HSE ASFR level-matched to WPP's 2023 TFR.

| Variant | 2023 input TFR | 2036 median TFR |
|---|---:|---:|
| Legacy WPP + empirical | 1.494468 | 1.5091 |
| Native WPP2024 | 1.448463 | 1.4492 |
| Native HSE RFD | 1.394056 | 1.3906 |
| HSE level-matched to WPP | 1.448463 | 1.4548 |

The HSE level-match multiplier is 1.039027844. Over 2024–2036 the mean absolute annual median difference is 0.0465 for native HSE versus WPP, but 0.0104 for level-matched HSE versus WPP. Thus much of the raw-source gap reflects the starting TFR level; the remaining age-pattern/trend difference is smaller but non-zero. This is a scenario sensitivity analysis, not a validation against future observed births. HSE and WPP territory and youngest-age definitions are not fully harmonized. Full interpretation and attribution: [Russia source-sensitivity report](docs/russia-abm-source-sensitivity.md).

## Full-country historical backtest — in progress

Current workflow on `main` commit `97380a7`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496

This latest run is rebuilding its inputs under the new fail-closed cohort validation. The preceding run on the parent revision was cancelled when the final origin-intersection check was merged. Earlier preparation completed successfully: WPP2024 panel, empirical TFR panel, and recorded NeuralTFR/BayesTFR historical forecasts. The full backtest will run ABM v0.2 for all 237 WPP territories, then require a common observed cohort across all three models and all three origins before publishing scores. No global performance scores are available yet.

## WPP2024 latest-release benchmark — complete

Run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534

The successful run compares ABM v0.2, the pinned 10-seed NeuralTFR forecast ensemble and the published WPP2024 BayesTFR projection from origin 2023. ABM used 100 stochastic replicates and 32 agents per single age. WPP source is pinned to `PPgp/wpp2024@2da7768ae64fc74105d3f9e98f9a74d37b62f99a`; NeuralTFR is pinned to `376fb7611a368f9e79d739a36612981cc35e77d7`.

| Модель | Стран | MAE | RMSE | sMAPE | Bias | Покрытие 80% | Покрытие 95% |
|---|---:|---:|---:|---:|---:|---:|---:|
| NeuralTFR | 69 | **0.0986** | 0.1843 | **5.13%** | +0.0314 | 73.9% | 91.3% |
| ABM v0.2 | 69 | 0.1083 | **0.1802** | 5.80% | +0.0516 | 94.2% | 97.1% |
| BayesTFR (WPP2024) | 69 | 0.1774 | 0.2934 | 9.23% | +0.1017 | 59.4% | 81.2% |

The primary window is 2024. NeuralTFR has the lowest MAE, sMAPE and female-exposure-weighted MAE; ABM has a marginally lower RMSE. The Holm-adjusted country-paired MAE test does not show a significant difference between ABM and NeuralTFR (p=1.0); NeuralTFR scores better than BayesTFR (adjusted p=0.00797). On this cohort, ABM intervals over-cover, while BayesTFR intervals under-cover relative to their nominal 80%/95% levels. All three central forecasts have positive bias.

Observed TFR is available for 70 countries in 2024 and 10 in 2025. The common three-model cohort retains 69 countries for 2024 and 9 countries for 2025 (78 cells in the extended 2024–2025 window). The 2025 result is a sparse diagnostic, not a basis for a global ranking. Full metrics, paired comparisons, source hashes and interpretation: [WPP2024 latest-release results](docs/wpp2024-latest-results.md). Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534/artifacts/18182765267.

The historical backtest is pseudo-real-time rather than strict vintage-matched: ABM and NeuralTFR use current revised historical inputs clipped at origin 2023; only BayesTFR uses the published WPP2024 forecast vintage. The three models also use different central functionals and interval constructions. The result is not evidence of global ABM parity and does not include IHME GBD 2021, whose published origin is 2021.

The benchmark code now also writes `coverage_by_country_year.csv`, showing which forecast is missing for every observed country-year that falls outside the common cohort. This diagnostic is covered by a regression test and will appear in the next WPP2024 workflow artifact after the change is merged.

## Long-run 2023–2100 experiment — in progress

Current workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52597692183

The run has downloaded WPP2024 inputs and HSE RFD files, built the WPP single-age panel and empirical TFR panel, prepared the BayesTFR annual input through 2023, and installed the R/BayesTFR dependencies. The active step is the full BayesTFR posterior to 2100. Later steps import the published NeuralTFR direct forecast through 2038 and the IHME GBD 2021 Reference forecast through 2100, run ABM with WPP2024 Medium future mortality, and combine the trajectories. **No completed posterior diagnostics or final 2100 scenario quantiles have been published yet.**

The separate all-territory ABM scenario (237 WPP areas through 2100) is running at https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369447. The four-way scenario comparison is for 2024–2038; from 2039–2100 the three directly available methods are ABM, BayesTFR and IHME GBD. NeuralTFR is not extrapolated beyond its published horizon.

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
