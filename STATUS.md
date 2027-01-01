# Implementation status — FertilityForecastLab (main: PRs #46–#53)

## Implemented and checked

- Official WPP2024 downloader and single-age panel builder; the processed panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100.
- Togo's 19 January 2026 UN WPP interim exposure update applied by location ID, year and single age.
- Empirical TFR preparation preserves raw rows, excludes records flagged as projections, retains unmatched source rows in the audit file, and aggregates observed country-years by median.
- **Current ABM implementation (merged):** PR #47 separates WPP female population stock from person-year exposure; PR #48 rejects invalid population stocks; PR #50 replaces weighted-representative event draws with binomial events over exact person counts in compressed latent-state groups; PR #52 adds nested initial-state/process uncertainty sampling. Earlier weighted-representative forecasts remain audit baselines. R0-03 and R0-04 are still under scientific validation: prototype convergence, parity calibration, calibrated country-specific latent priors, and full predictive-interval coverage have not yet been established.
- ABM fertility age schedules are harmonized to observed empirical TFR through each forecast origin; historical backtests exclude future observed TFR values.
- ABM uses separate deterministic BLAKE2b seed namespaces for the country-origin initial latent state and the event-process replicates. R0-04 adds nested state-replicate and process-replicate namespaces; state replicate zero preserves the R0-03 baseline stream.
- NeuralTFR, PooledSplineQR and BayesTFR recorded forecast importers, common-cohort evaluation, pooled and origin-specific scores, country-level errors and country-paired bootstrap/Holm comparisons.
- The WPP2024 latest-release benchmark records every observed country-year, each model's forecast availability and the reason a cell is excluded from the four-model common cohort.
- Full-country report generator and workflow are implemented; WPP frames are now partitioned once by ISO3 to avoid repeated scans of the 3.6-million-row panel.
- Historical CI snapshot: **90 tests passed** on pooled-spline functional revision `aa01612e` (runs [52703647905](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52703647905) and [52703654430](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52703654430)). This is not the current test count. The current main-branch suite passed after PR #52 in run [53108891098](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891098); PR #53 also passed on its head before merge.
- The updated global historical benchmark fails closed unless all four models (ABM-reconstruction, NeuralTFR, PooledSplineQR and BayesTFR), all three origins (1995, 2000, 2006), and at least one common observed country-origin-year cell per origin survive the final observed-outcome intersection.
- Local-only NES/RusFMD importer added; it validates and normalizes locally downloaded fertility/mortality TXT files, preserves region/sex codes, and keeps observations out of Git under the provider's data-use restrictions. Real NES files have not yet been imported or validated in CI.

## Integration under review: pooled spline quantile regression

The NeuralTFR paper's pooled spline quantile-regression baseline is integrated on branch `codex/add-pooled-spline-qr-2026-12-30`. Historical and origin-2023 forecasts are imported from recorded outputs at pinned upstream commit `376fb7611a368f9e79d739a36612981cc35e77d7`. The NeuralTFR refresh workflow additionally fits the same pinned author implementation on the exact origin-2025 panel used by NeuralTFR-2025; upstream source and restricted training data are not copied into this repository.

- The historical full-country backtest adds PooledSplineQR as a fourth method at origins 1995, 2000 and 2006, with the same strict observed country-origin-year intersection as ABM, NeuralTFR and BayesTFR.
- The 2023-origin long-run scenario adds PooledSplineQR as a fifth method only through 2038. It is not extrapolated to 2100; the post-2038 comparison remains ABM, BayesTFR and IHME GBD 2021.
- The importer validates WPP location mapping, test-row selection, all five quantiles and non-crossing quantile order. The origin-2025 fit saves a coefficient checkpoint and a manifest with data, forecast and model hashes plus the exact hyperparameters.
- The latest functional revision `aa01612e` passes both push and pull-request CI (**90 tests**). Only documentation status changed afterwards. The 2025 spline fit and direct trajectory comparison are not yet run; they are part of the refresh workflow, not CI tests. The archived three-model figures below are not results for the four-model benchmark.

## Historical ABM v0.2 pilot — archived pre-R0-02/R0-03 audit baseline

> These scores were produced before both the population-stock/exposure correction and the person-count event correction. They are retained for audit only and are not validation results for the current ABM candidate. See [the controlled R0-02 before/after comparison](reports/pilot/r0-02-stock-exposure-correction.md).

Current independent-seed run on `main`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421  
Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421/artifacts/18185735741. The former shared-seed baseline is retained at run 52599369485.

The data artifact contains WPP/empirical inputs, model forecasts, run hashes and the generated report. The evaluation uses 225 identical country-origin-year observations over five countries (CHN, IND, NGA, RUS, USA), 15-year forecast horizon, origins 1995/2000/2006.

| Model | MAE | RMSE | sMAPE | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2828 | 0.3549 | 13.84% | 50.7% | 63.1% |

NeuralTFR led the point metrics in this archived run. The old weighted-representative ABM's MAE was effectively equal to BayesTFR but its sMAPE and interval scores were worse; its coverage was 50.7% (nominal 80%) and 63.1% (nominal 95%). The country-paired tests have only five independent clusters and do not establish significant point-error differences after Holm correction. The new 10-replicate median differs from the previous shared-seed run by a mean absolute 0.1085 TFR across the same cells, which makes the need for a nested replicate-count experiment clear. Full detail is in reports/pilot/v0.2-representative-agent-results.md.

The v0.1 aggregate-population ABM results are superseded and retained only as an audit baseline in reports/pilot/first-five-country-results.md.

## Russia fertility-source sensitivity, 2024–2036 — archived pre-R0-02/R0-03 baseline

Current run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439  
Artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439/artifacts/18184307041  
Prior shared-seed run retained for comparison: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52598199418

The four historical ABM v0.2 runs below used WPP2024 exposure as the initial weighted stock and weighted-representative event draws. They predate the R0-02 population-stock correction and R0-03 person-count event candidate. Their results are retained as audit baselines only. The new PR #50 Russia source-sensitivity artifact uses WPP female population stocks at origin, estimates person-years from stock and age-specific `qx`, uses 32 latent-state prototypes and 200 person-count process replicates with one fixed Russia/origin latent state.

| Variant | 2023 input TFR | 2036 median TFR |
|---|---:|---:|
| Legacy WPP + empirical | 1.494468 | 1.4770 |
| Native WPP2024 | 1.448463 | 1.4306 |
| Native HSE RFD | 1.394056 | 1.3836 |
| HSE level-matched to WPP | 1.448463 | 1.4385 |

**Corrected R0-03 Russia source-sensitivity run:** PR #51 validation run [53106825358](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358), artifact [18387963801](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358/artifacts/18387963801). Its README and manifest were downloaded and inspected after the report-generator fix; they correctly describe WPP population stocks, person-count binomial events, 32 latent-state prototypes and fixed-country-origin process replicates. The four source variants remain scenario sensitivities, not a future-accuracy ranking. Mean 80% process-only interval widths are 0.003404 (legacy WPP+empirical), 0.003321 (native WPP), 0.003240 (native HSE) and 0.003220 (HSE level-matched) TFR. These are far too narrow to represent total predictive uncertainty; F-18 is fixed on main by PR #51.

The HSE level-match multiplier is 1.039027844. Over 2024–2036 the mean absolute annual median difference is 0.0494 for native HSE versus WPP, but 0.0182 for level-matched HSE versus WPP. Thus much of the raw-source gap still reflects the starting TFR level; the remaining age-pattern/trend difference is smaller but non-zero. The new random-stream allocation changes scenario medians relative to the prior 200-replicate run by a mean absolute 0.011–0.016 TFR points across variants. This is a scenario sensitivity analysis, not a validation against future observed births. HSE and WPP territory and youngest-age definitions are not fully harmonized. Full interpretation and attribution: [Russia source-sensitivity report](docs/russia-abm-source-sensitivity.md).

## Full-country historical backtest — completed four-model comparison

**Primary run:** [52711393275](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52711393275), success. **Detailed run:** [52717369269](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52717369269), success. **Artifacts:** primary `18226727796`, detailed `18226083579`.

The strict four-model cohort is **210 ISO3 areas and 8,100 observed country-origin-year cells** across origins 1995, 2000 and 2006 (15-year horizon). Models are ABM v0.2, NeuralTFR, PooledSplineQR and BayesTFR.

| Model | MAE | RMSE | sMAPE | Coverage 80% | Coverage 95% | Winkler 95 |
|---|---:|---:|---:|---:|---:|---:|
| ABM v0.2 | 0.2858 | 0.4098 | 11.81% | 60.2% | 71.4% | 3.7734 |
| NeuralTFR | 0.2494 | 0.3734 | 9.72% | 81.2% | 95.6% | **1.6244** |
| PooledSplineQR | **0.2454** | **0.3697** | **9.56%** | 81.2% | 96.0% | 1.6890 |
| BayesTFR | 0.2847 | 0.4523 | 10.65% | 80.1% | 94.1% | 1.8211 |

PooledSplineQR and NeuralTFR are tied in point accuracy within statistical uncertainty. NeuralTFR has the best 95% interval score. BayesTFR has the best unconditional historical quantile calibration. ABM's interval coverage is materially too low, especially at long leads.

Automatic detailed analysis adds equal-country-year and female-exposure-weighted scores, origin/lead/fertility-band breakdowns, country-level errors, quantile calibration and SHA-256 input manifests. It reproduces the primary pooled metrics. Full report: [four-model historical comparison](docs/global-historical-four-model-results.md); protocol: [detailed backtest analysis](docs/detailed_backtest_analysis.md). The earlier three-model shared-seed results remain archived separately.

ABM produced forecasts for all 237 WPP areas, using empirical-TFR calibration in 230 and WPP-ASFR fallback in seven (ESH, FLK, LKA, PSE, SDN, VAT, WLF). The historical report's common-cohort figures exclude any cells without a valid observed outcome and all four model forecasts. This is an origin-cut pseudo-real-time backtest using current revised sources, not exact frozen historical vintages.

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


## FertilityForecastStack — research candidate v0.1.0

- Added a horizon-banded, non-negative quantile ensemble of NeuralTFR, PooledSplineQR and ABM v0.2. The learned weights minimize country-balanced MAE with simplex constraints and shrinkage toward equal weights.
- Fitting is leakage-aware: both forecast origin and actual target year must be strictly earlier than the deployment origin. Lead bands 1–5, 6–10 and 11–15 fall back to global weights when sample thresholds are not met.
- Inference keeps partial coverage usable by renormalizing weights over available components; each output row records component_count and components_used.
- Local exploratory revalidation on 30 December 2026: historical rolling-origin MAE/RMSE at origins 2000 and 2006 were 0.2441/0.3680 and 0.1986/0.2961 respectively. At origin 2006, a 5,000-replicate country-cluster bootstrap shows lower country-macro MAE than PooledSplineQR (95% interval −0.0097 to −0.0006 TFR), but not a conclusive advantage over NeuralTFR (−0.0092 to +0.0006).
- The 2024 non-IHME diagnostic cohort (69 countries) gave MAE/RMSE 0.0981/0.1787 for the stack versus 0.0986/0.1843 for NeuralTFR; the bootstrap difference includes zero. This is not a complete six-method result.
- The WPP2024 benchmark workflow is extended to train and score the stack alongside all five reference methods. The final six-method scores will only be claimed after that workflow succeeds on main.
- Scientific status: promising candidate; not yet established as the most accurate model. A deterministic 20% country-held-out diagnostic now exists, but 95% country-cluster intervals overlap zero versus NeuralTFR and PooledSplineQR. More holdout seeds, rolling origins and the full six-method common-cohort benchmark remain required.



## 2027-01-01 scientific roadmap baseline

The project now uses [`ROADMAP.md`](ROADMAP.md) as the authoritative development plan and [`docs/audit_findings.md`](docs/audit_findings.md) as the unresolved scientific findings register. These must be checked and updated in every substantive model/data PR.

Initial high-priority items:
- **R0-01:** develop a source-aware measurement model; the median empirical TFR panel remains a useful baseline, not a fully harmonized latent-truth series.
- **R0-02:** correct the ABM distinction between population stock and person-year exposure.
- **R0-03/R0-04:** repair representative-agent event sampling, parity initialization and uncertainty decomposition.
- **R0-05:** build the official 2026 births monitor against a frozen WPP2024 medium-variant baseline.
- **R1-01/R1-02:** move toward coherent ASFR-first forecasting and separate period, tempo, cohort and absolute-birth outcomes.
- **R1-03–R1-07:** strengthen vintage-matched backtesting, temporal/country holdouts, proper probabilistic scores, demographic baselines and run-scoped artifact integrity.

### 2026 births monitoring — initial snapshot

Added a sourced partial-year snapshot in `data/sources/births_2026_partial_vs_wpp2024.csv`, methodology and limitations in `docs/2026_births_vs_un_wpp2024.md`, and a reproducible summarizer in `scripts/summarize_2026_births_vs_un.py`.

As of 1 January 2027, the worldwide actual-versus-UN deviation for 2026 is **not yet observable**: the snapshot contains provisional national partial-year and rolling-12-month observations, not complete worldwide calendar-year counts. A simple prior-year seasonal-share nowcast is computed only where same-period and full-prior-year counts are available. Direct ingestion and verification of the raw UN WPP2024 births indicator remains outstanding.

This is an initial implementation of R0-05, not its completion. The first PR must pass the project test workflow before merge.


## R0-02 — ABM population-stock/exposure correction in progress

The ABM input panel now imports both WPP female population stocks (`PopulationBySingleAgeSex`) and female person-year exposure (`PopulationExposureBySingleAgeSex`) as separate columns. The ABM initializes representative women from the population stock. During each annual forecast step, it estimates person-years as the stock at the WPP reference date multiplied by `1 - qx/2`, assuming deaths are distributed uniformly within the year; birth-event probabilities are calibrated to this same exposure fraction. The assumption excludes migration and other within-year stock changes.

The single-age WPP downloader now obtains both historical and Medium-variant population-stock files. ABM country, historical, long-run and replicate-sensitivity runners now pass the stock column rather than exposure. Regression tests assert that the two measures remain separate and that the simulated exposure adjustment is applied.

**Implementation status:** the stock/exposure separation and fail-closed validation are merged in PRs #47 and #48. The midpoint-mortality approximation `stock × (1 − qx/2)` is still a first-order estimate: it assumes deaths are uniformly distributed within annual intervals and omits migration and within-year stock changes. The first matched five-country before/after study is recorded above; it did not improve point MAE and did not establish scientific superiority. The global historical backtest [53108891109](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891109), 237-area 2100 scenario [53108891182](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891182), and WPP2024 latest benchmark [53108891229](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891229) were running on main commit `2e905bb0` at this status snapshot. R0-02 remains IN PROGRESS until age/cohort accounting, Lexis-consistent exposure and migration handling are validated.


### R0-02 follow-up — fail-closed stock input validation

The ABM now validates the initial single-age stock vector before creating agents. Non-finite or negative stock values, duplicate age rows, non-integer ages and ages outside 0–100 stop the run with an explicit error. Missing stock is no longer silently coerced to zero. Regression tests cover missing and negative stock values and duplicate age rows. R0-02 remains in progress until the new scientific workflows and exposure-accounting checks pass.


## R0-02 — controlled ABM stock/exposure correction comparison

The first matched five-country pilot using the corrected implementation completed successfully in [run 53055992106](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106), artifact [18366354553](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106/artifacts/18366354553). It scored the same 225 country-origin-year cells (CHN, IND, NGA, RUS, USA; origins 1995/2000/2006; 15 leads) as pre-correction run [52615346421](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421).

| ABM version | MAE | RMSE | sMAPE | Coverage 80% | Coverage 95% | Winkler 95 |
|---|---:|---:|---:|---:|---:|---:|
| Pre-R0-02 | 0.282842 | 0.354935 | 13.8379% | 50.67% | 63.11% | 3.5676 |
| Stock-based R0-02 | 0.286600 | 0.359338 | 13.8879% | 50.67% | 64.89% | 3.4679 |

Point accuracy is slightly worse on this small pilot; interval scores improve modestly, while coverage remains far below nominal. The whole-country paired bootstrap for the country-macro MAE difference (new minus old) is +0.003759 TFR, 95% interval [-0.001966; +0.009487], based on only five country clusters. This does **not** establish a performance improvement. The change fixes the demographic stock/exposure definition; it does not solve representative-agent variance, parity initialization, behavioural-prior calibration, migration or structural uncertainty.

Reproducible outputs and hashes: [R0-02 comparison report](reports/pilot/r0-02-stock-exposure-correction.md), [overall metrics](reports/pilot/r0-02-stock-exposure-comparison/overall.csv), [origin scores](reports/pilot/r0-02-stock-exposure-comparison/by_origin.csv), [country scores](reports/pilot/r0-02-stock-exposure-comparison/by_country.csv), [comparison manifest](reports/pilot/r0-02-stock-exposure-comparison/comparison_manifest.json). The full-country historical, modern and 237-area 2100 scenarios still need to complete on the corrected model before R0-02 can pass its scientific acceptance gate.

## R1-07 — pilot output provenance and stale-artifact prevention

F-16 (stale checked-in files in pilot artifacts) is fixed by PR #49: the workflow now uploads only run-scoped outputs and generates country scores from the exact common cohort. The artifact from run [53056980563](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53056980563) was downloaded and inspected. F-17 (hard-coded pilot event semantics) is fixed by PR #50: report semantics are explicit CLI inputs; corrective run [53059647563](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53059647563) produced an inspected artifact with the forecast CSV byte-identical to the original. F-18 (stale Russia source-sensitivity prose) is fixed by PR #51: run [53106825358](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358) and artifact [18387963801](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53106825358/artifacts/18387963801) were inspected. PR #53 adds explicit ABM settings to the data-pilot run manifest; its artifact was also downloaded and inspected. R1-07 stays IN PROGRESS as a continuous repository-wide release gate, but F-16/F-17/F-18 are fixed on main.

PR #47 merged the stock/exposure correction at commit `2bf77906d23dbbb1fd984a15f7c317199575c3b5`. PR #48 merged fail-closed ABM stock validation at commit `e743a644a0f658329a7de2229d700e153ef3be04`; its CI passed 152 tests with 2 skipped.


## R0-04 — uncertainty decomposition protocol

Phase-one nested uncertainty engine is merged in PR #52 and implemented in `scripts/run_abm_nested_uncertainty.py`: 50 outer initial-state draws × 20 inner event-process replicates per country/origin, 32 prototypes per age, separate deterministic seed namespaces, pooled predictive quantiles, and raw/Monte-Carlo-corrected variance components. The outer-state component is prior-induced sensitivity under generic global synthetic priors and an approximate parity initializer, not an empirically calibrated posterior for a country's true initial composition. Main workflow [53108891113](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891113) was running after input downloads; its test stage had passed. Parameter/hyperprior, data-vintage/measurement, migration and structural uncertainty remain unimplemented. R0-04 is OPEN for scientific acceptance until the 50×20 artifact is inspected, variance components stabilize, total predictive intervals are calibrated on untouched historical cells, and the missing uncertainty sources are addressed.

## F-03 — age-parity initialization from HFD inputs

Added a local-only HFD `XXXparity.txt` importer and ABM adapter on branch `codex/hfd-parity-initialization-2027-01-01`. The importer requires an explicit HFD `PopName` → WPP ISO3 mapping and HFD `Area`; it uses only same-calendar-year 1 January point-in-time counts, one-year ages 15–49, age-classified `Cohort='.'`, `Access=O`, `LDB=1`, and known numeric parity categories whose sum reconciles to `Parity=TOT`. Exposure rows, `UNK`/confidential parity mass, incomplete ages and mismatched totals fail closed. Open-ended top parity is collapsed to `max_parity` (default 6) and recorded. The local normalized distribution and provenance manifest are written under git-ignored `data/local/hfd/`; raw/provider-licensed inputs and derived parity data are not committed or uploaded to public CI. The importer refuses non-zero year gaps in the production CLI; an old census distribution must not be silently applied to a later WPP stock without a cohort-transition model.

ABM initialization can now consume the age-specific parity shares across single-country forecasts, full historical backtests, source/long-run scenarios, prototype and replicate sensitivity, and nested uncertainty runs using `--hfd-parity-dir data/local/hfd`. A matching valid file is used; an absent file explicitly falls back to the existing Poisson cohort approximation; a present but invalid/mismatched file stops the calculation. Forecast/backtest outputs and manifests record parity source, HFD reference year/area and file hashes where available. No HFD data have been imported into the public repository, and no global parity coverage or forecast gain is claimed yet.

**Scientific status:** implementation is in the PR branch; CI and matched validation remain pending. HFD availability is partial, Jan-1 source counts and WPP mid-period stocks are not exactly same-day measures, and open-top coding is an assumption. F-03 remains OPEN until the country/age coverage and fallback rates are measured on actual registered inputs, top-code sensitivity is assessed, and out-of-sample forecast performance is evaluated.

## R0-03 — compressed person-count event model (merged; scientific validation in progress)

Implementation merged by PR #50 (merge commit `89d0e8ae58ec7e4c5e059227caab898534272e6c`). The ABM stores compressed person-state groups with integer counts of real women and unit weights; `agents_per_age` controls latent-state prototype resolution, while births and survival are sampled binomially over people. Initial latent-state populations are held fixed across inner process replicates using separate deterministic seed streams. The code is in `main`; R0-03 scientific acceptance remains open pending prototype convergence, parity calibration, observed-event variance checks and complete global backtesting.

Regression tests assert that total population is conserved at 8 and 64 prototypes, each person has unit weight, and a 250,000-person group with 10% birth probability produces a plausible binomial count. The initial latent-state population is now sampled once per country/origin with a dedicated seed and reused across event replicates; each replicate has an independent event seed. Thus the current intervals condition on the sampled latent population and do not include latent-state initialization uncertainty. That uncertainty remains a separate R0-04 task. The explicitly labeled post-R0-03 five-country pilot completed in [corrective run 53059647563](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53059647563), artifact [18368083928](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53059647563/artifacts/18368083928). The original run 53058405979 had an incorrect hard-coded model description; the corrected run's README was inspected, and its ABM forecast CSV is byte-identical to the original forecast output. On the same 225 country-origin-year cells as the R0-02 baseline, MAE improved 0.286600 → 0.269764 and RMSE 0.359338 → 0.348355. However, the process-only 80%/95% intervals collapsed to mean widths 0.00210/0.00284, with coverage only 0.44%/1.33% (versus 50.67%/64.89% for R0-02). Winkler scores worsened substantially. The country-macro MAE difference is −0.016837 with five clusters and a 95% bootstrap interval [−0.035951; +0.002462], so a reliable point-accuracy gain is not established. This result is diagnostic, not model acceptance. The comparison also changes two factors at once: person-count event draws and fixed initial latent states; a separate nested uncertainty experiment is required. The initial workflow README mislabelled the new forecast as pre-R0-03; F-17 records this and the summarizer/workflow have been changed to require explicit event/initialization semantics. See [R0-03 pilot report](reports/pilot/r0-03-person-count-events.md) and its CSV/manifest companions. All earlier ABM full-country, modern and long-run scores still predate the person-count event mechanism.

**Pilot outcome:** MAE improved 0.286600 → 0.269764 and RMSE 0.359338 → 0.348355 on the same 225 cells, but 80%/95% coverage collapsed to 0.44%/1.33%, with mean widths 0.00210/0.00284. Winkler scores worsened from 1.5210/3.4679 to 2.6895/10.7380. A five-country cluster bootstrap gives country-macro MAE difference −0.016837 and 95% interval [−0.035951; +0.002462], so the point-accuracy gain is not statistically established. See [R0-03 pilot report](reports/pilot/r0-03-person-count-events.md) and [machine-readable comparison](reports/pilot/r0-03-person-count-comparison/comparison_manifest.json).

Acceptance remains open. Prototype workflow [53108891144](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891144) (8/16/32/64/128 prototypes × 100 event replicates), full-country historical backtest [53108891109](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891109), and 237-area 2100 scenario [53108891182](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891182) were running on main commit `2e905bb0`. The nested R0-04 run [53108891113](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891113) separately samples 50 outer states ×20 process replicates. R0-03 remains IN PROGRESS until prototype/Monte-Carlo convergence, parity initialization (F-03) and event-variance calibration against observed births/deaths are demonstrated. Earlier weighted-representative score tables remain audit baselines.


### R0-03 report-semantics correction

F-17 is fixed on main by PR #50: the pilot report generator requires explicit `--abm-event-semantics` and `--initial-state-policy` inputs; the corrective run [53059647563](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53059647563) produced an inspected artifact with correct person-count/fixed-state labels. PR #51 likewise fixed F-18 in the Russia report; PR #53 added explicit ABM settings to the pilot run manifest and its artifact was inspected. R1-07 remains a continuous integrity gate, but these three findings are no longer pending merge.


## Current main-branch scientific validation snapshot — 2027-01-01

Main is at `7240419e89249505c9f63b7e61d00ee2bbb0f478` after PR #53. PRs #46–#53 are merged. Main Python tests passed in [run 53108891098](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891098) (post-PR #52) and [run 53109125498](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53109125498) (post-PR #53).

The following main-branch scientific workflows were running at this snapshot; successful setup/download steps do not count as a completed scientific result:

| Work package | Run | Status at snapshot |
|---|---:|---|
| R0-04 nested 50×20 uncertainty | [53108891113](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891113) | WPP panel preparation in progress; nested run not yet started |
| R0-03 prototype sensitivity 8/16/32/64/128 | [53108891144](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891144) | WPP panel prepared; sensitivity run in progress |
| R0-03 replicate sensitivity 10–500 | [53108891056](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891056) | WPP panel preparation in progress |
| Full-country historical backtest, 237 areas | [53108891109](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891109) | WPP panel prepared; ABM run not yet completed |
| Full 237-area scenario through 2100 | [53108891182](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891182) | WPP/HSE sources loaded; panel/forecast steps in progress |
| WPP2024 latest benchmark | [53108891229](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891229) | Historical training preparation in progress |
| Long-run scenario | [53108891080](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891080) | Queued/running |
| Data pilot with run metadata | [53109125511](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53109125511) | Running on main SHA 7240419e |

Do not treat these runs as completed or publish global scores until their artifacts, manifests, common-cohort definitions and model revision are inspected. The 2026 birth monitor remains partial-year only; worldwide actual-vs-UN deviation is not yet available.
