# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- ABM simulation seeds are deterministically derived by BLAKE2b from base seed, ISO3, forecast origin and replicate index; repeated country-origin-replicate runs are reproducible and distinct countries/origins do not reuse the same initial stream.
- NeuralTFR, PooledSplineQR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- The WPP2024 latest-release benchmark records every observed country-year, each model's forecast availability and the reason a cell is excluded from the four-model common cohort.
- Full-country report generator and workflow are implemented; WPP frames are now partitioned once by ISO3 to avoid repeated scans of the 3.6-million-row panel.
- **90 Python tests passed** on pooled-spline functional revision `aa01612e` in both push run [52703647905](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52703647905) and pull-request run [52703654430](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52703654430); only status-documentation metadata changed afterwards.
- The updated global historical benchmark fails closed unless all four models (ABM-reconstruction, NeuralTFR, PooledSplineQR and BayesTFR), all three origins (1995, 2000, 2006), and at least one common observed country-origin-year cell per origin survive the final observed-outcome intersection.
- Local-only NES/RusFMD importer added; it validates and normalizes locally downloaded fertility/mortality TXT files, preserves region/sex codes, and keeps observations out of Git under the provider's data-use restrictions. Real NES files have not yet been imported or validated in CI.

## Integration under review: pooled spline quantile regression

The NeuralTFR paper's pooled spline quantile-regression baseline is integrated on branch `codex/add-pooled-spline-qr-2026-12-30`. Historical and origin-2023 forecasts are imported from recorded outputs at pinned upstream commit `376fb7611a368f9e79d739a36612981cc35e77d7`. The NeuralTFR refresh workflow additionally fits the same pinned author implementation on the exact origin-2025 panel used by NeuralTFR-2025; upstream source and restricted training data are not copied into this repository.

- The historical full-country backtest adds PooledSplineQR as a fourth method at origins 1995, 2000 and 2006, with the same strict observed country-origin-year intersection as ABM, NeuralTFR and BayesTFR.
- The 2023-origin long-run scenario adds PooledSplineQR as a fifth method only through 2038. It is not extrapolated to 2100; the post-2038 comparison remains ABM, BayesTFR and IHME GBD 2021.
- The importer validates WPP location mapping, test-row selection, all five quantiles and non-crossing quantile order. The origin-2025 fit saves a coefficient checkpoint and a manifest with data, forecast and model hashes plus the exact hyperparameters.
- The latest functional revision `aa01612e` passes both push and pull-request CI (**90 tests**). Only documentation status changed afterwards. The 2025 spline fit and direct trajectory comparison are not yet run; they are part of the refresh workflow, not CI tests. The archived three-model figures below are not results for the four-model benchmark.

## Historical ABM v0.2 pilot — current independent-seed baseline

Current independent-seed run on `main`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421  
Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421/artifacts/18185735741. The former shared-seed baseline is retained at run 52599369485.

The data artifact contains WPP/empirical inputs, model forecasts, run hashes and the generated report. The evaluation uses 225 identical country-origin-year observations over five countries (CHN, IND, NGA, RUS, USA), 15-year forecast horizon, origins 1995/2000/2006.

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2828 | 0.3549 | 13.84% | 50.7% | 63.1% |

NeuralTFR leads the point metrics. ABM's MAE is effectively equal to BayesTFR but its sMAPE and interval scores are worse; current ABM coverage is 50.7% (nominal 80%) and 63.1% (nominal 95%). The country-paired tests have only five independent clusters and do not establish significant point-error differences after Holm correction. The new 10-replicate median differs from the previous shared-seed run by a mean absolute 0.1085 TFR across the same cells, which makes the need for a nested replicate-count experiment clear. Full detail is in reports/pilot/v0.2-representative-agent-results.md.

The v0.1 aggregate-population ABM results are superseded and retained only as an audit baseline in reports/pilot/first-five-country-results.md.

## Russia fertility-source sensitivity, 2024–2036 — current independent-seed run complete

Current run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439  
Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439/artifacts/18184307041  
Prior shared-seed run retained for comparison: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52598199418

Four ABM v0.2 runs share origin 2023, WPP2024 exposure and Medium mortality, base seed `20261229`, 32 agents per age and 200 replicates. Each stream is derived from base seed, ISO3, origin and replicate index, so the four variants for Russia share corresponding random streams.

| Variant | 2023 input TFR | 2036 median TFR |
|---|---:|---:|
| Legacy WPP + empirical | 1.494468 | 1.4770 |
| Native WPP2024 | 1.448463 | 1.4306 |
| Native HSE RFD | 1.394056 | 1.3836 |
| HSE level-matched to WPP | 1.448463 | 1.4385 |

The HSE level-match multiplier is 1.039027844. Over 2024–2036 the mean absolute annual median difference is 0.0494 for native HSE versus WPP, but 0.0182 for level-matched HSE versus WPP. Thus much of the raw-source gap still reflects the starting TFR level; the remaining age-pattern/trend difference is smaller but non-zero. The new random-stream allocation changes scenario medians relative to the prior 200-replicate run by a mean absolute 0.011–0.016 TFR points across variants. This is a scenario sensitivity analysis, not a validation against future observed births. HSE and WPP territory and youngest-age definitions are not fully harmonized. Full interpretation and attribution: [Russia source-sensitivity report](docs/russia-abm-source-sensitivity.md).

## Full-country historical backtest — prior three-model baseline; independent-seed rerun completed

Prior shared-seed run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496  
Earlier independent-seed run on `main` completed successfully: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346422  
Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496/artifacts/18182407464  
Run code commit: `97380a7c3caa4820701c717dc28492f7d99444ba`.

ABM v0.2 ran for all 237 WPP ISO3 areas, using 10 replicates and 32 representatives per age. The fail-closed cohort validation required exactly ABM-reconstruction, NeuralTFR and BayesTFR, all three forecast origins (1995, 2000, 2006), and an observed common intersection that retained every origin. The final cohort contains **210 areas and 8,100 country-origin-year cells**: 3,105 at origin 1995 (207 areas), 2,790 at origin 2000 (186 areas), and 2,205 at origin 2006 (147 areas).

### Pooled common-cohort results

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage | Winkler 80 | Winkler 95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| NeuralTFR | **0.2494** | **0.3734** | **9.72%** | 81.2% | 95.6% | **1.1434** | **1.6244** |
| BayesTFR | 0.2847 | 0.4523 | 10.65% | 80.1% | 94.1% | 1.2739 | 1.8211 |
| ABM-reconstruction | 0.2849 | 0.4108 | 11.75% | 61.3% | 72.3% | 1.5945 | 3.6974 |

NeuralTFR has the lowest point-error and interval scores. ABM's pooled MAE is effectively tied with BayesTFR, but its sMAPE and probabilistic scores are worse. In the archived shared-seed run, lead-wise MAE rose from 0.1678 at lead 1 to 0.4605 at lead 15 while mean 80% interval width remained near 0.54; 80% coverage fell from 84.3% to 42.7%. This indicates that the interval mechanism did not represent the growth of horizon error; the new independent-seed rerun must confirm whether this is robust.

The common-cohort country-paired analysis finds a positive country-average MAE difference for ABM versus NeuralTFR (+0.0339; 95% country-bootstrap CI +0.0107 to +0.0585; Holm-adjusted signed-rank p=0.00048), and for BayesTFR versus NeuralTFR (+0.0508; CI +0.0283 to +0.0753; p=0.00209). For ABM versus BayesTFR, the bootstrap CI for the mean country difference includes zero (−0.0544 to +0.0193); the Wilcoxon p-value tests a signed-rank location parameter, not that mean difference. Accordingly, the project does not claim a decisive ABM mean-MAE advantage over BayesTFR.

ABM used observed empirical TFR calibration in 230 areas and a WPP-ASFR fallback in seven (ESH, FLK, LKA, PSE, SDN, VAT, WLF). Full interpretation, per-origin metrics, cohort sizes, paired-test methodology and limitations: [global historical results](docs/global-historical-results.md).

This is a pseudo-real-time origin-cut evaluation, not a strict vintage-matched backtest. The current WPP2024 and empirical data vintages are used and truncated at each origin; upstream NeuralTFR/BayesTFR forecast records are used as supplied. IHME GBD 2021 is excluded because its published origin is 2021 and is evaluated separately in the long-run multi-origin scenario. The ABM's 10 simulation replicates are insufficient for stable extreme-quantile estimation, and its intervals omit uncertainty in behavioural parameters, migration, data vintages and model structure.
## WPP2024 latest-release benchmark — prior shared-seed baseline; independent-seed rerun in progress

Prior shared-seed run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534  
Current independent-seed rerun on `main`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346311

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

Current resumable main workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52698202272

Preparation completed successfully: WPP2024 inputs and HSE RFD files were downloaded, the WPP single-age panel and empirical TFR panel were built, and the BayesTFR annual input through 2023 was prepared. The active job is the first Phase-II BayesTFR MCMC chunk. The five-method integration is staged in PR #30; it is deliberately not merged while this main-branch MCMC run is active, because the workflow cancels an older run when a new main revision starts. **No completed posterior diagnostics or final 2100 scenario quantiles have been published yet.**

The separate all-territory ABM scenario (237 WPP areas through 2100) with the current seed scheme is running at https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346492. The five-way scenario comparison is for 2024–2038; from 2039–2100 the three directly available methods are ABM, BayesTFR and IHME GBD. Neither NeuralTFR nor PooledSplineQR is extrapolated beyond its published horizon.

## NeuralTFR refresh: новая обученная версия, origin=2025

- PR #24 принят в `main`; merge commit: `621c2164c3a8da136f23ae3f11fdcf1bcb64ed80`.
- Источники и методика: [docs/neuraltfr_data_refresh.md](docs/neuraltfr_data_refresh.md). В публичном проекте лежит национальный годовой TFR supplement (13 country-year значений, 8 стран) и отдельный набор оперативных показателей 2026 года. HFC observations и merged training panel создаются внутри runner и не публикуются.
- Полный обучающий запуск с HFC и национальными дополнениями завершился успешно: [run 52635216029](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52635216029). Все стадии прошли: подготовка панели с жёстким cutoff 2025, установка CPU runtime, обучение десяти seed (1234–1243), проверка checkpoint-файлов, построение прогнозов 2026–2040, коммит моделей и загрузка резервного артефакта.
- Все десять весов уже находятся в PR #26 в каталоге `models/neuraltfr-2025/`; каждый файл имеет размер 12,357 байт. Manifest `models/neuraltfr-2025/checkpoint_sha256.json` содержит SHA-256 всех десяти файлов. Проверка против содержимого обучающего артефакта подтвердила совпадение всех десяти контрольных сумм.
- Резервный Actions Artifact: [artifact 18193732339](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52635216029/artifacts/18193732339), срок хранения 90 дней. В нём находятся checkpoint-файлы, forecasts, run metadata и aggregate source audit; HFC archive, individual HFC records и merged training panel исключены.
- PR #26 переносит веса и документацию в `main`; прямой forecast от origin=2025 покрывает только территории с наблюдением, заканчивающимся фактом за 2025 год. Покрытие определяется по фактическому набору прогнозов и не приравнивается к 237 территориям WPP.

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country diagnostic cohort is too small for global or strong inferential conclusions.
- Full-country historical, WPP2024 latest-release and 2100 scenarios are being rerun under the independent country-origin-replicate seed scheme; the earlier completed metrics above are explicitly labelled as prior-seed baselines.
- The ABM's education, income, housing and reproductive-behaviour attributes still use latent priors rather than harmonized global microdata estimates.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented.
- ABM intervals still omit behavioural-parameter, data-vintage, migration and model-structure uncertainty.
- WPP2024 history is a current revised data vintage, not a fully archived real-time vintage backtest.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by full-country leakage-controlled backtests and independent behavioural calibration.
