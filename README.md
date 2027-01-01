# Fertility Forecast Lab

**Reproducible fertility forecasting research: five external reference methods, FertilityFusionNet and a leakage-safe forecast ensemble.**

This repository implements five external reference methods, one derived ensemble, and one project-native neural architecture:

1. **Agent-based model (ABM):** fertility-focused reconstruction of the high-level design in Makarov et al. (2023). It is not the authors' original simulator; the paper does not publish the exact birth-decision equations, fitted parameters, micro-population or original source code.
2. **NeuralTFR:** published GRU encoder-decoder model and recorded forecasts, used as an external pinned reference: https://github.com/FaMori/NeuralTFR
3. **PooledSplineQR:** the authors' pooled spline quantile-regression baseline, using shared coefficients across countries. Historical and 2023-origin forecasts are imported from the pinned NeuralTFR repository; the direct origin-2023 horizon ends in 2038. The 2025 refresh workflow also fits the same pinned implementation on the exact refreshed panel used by NeuralTFR-2025, producing a same-origin forecast for 2026–2040: https://arxiv.org/abs/2605.23858
4. **BayesTFR:** Bayesian hierarchical fertility forecasting model implemented by the R package used in the UN projection framework: https://cran.r-project.org/package=bayesTFR
5. **IHME GBD 2021:** the Global Burden of Disease fertility model's published Reference-scenario forecast, used as an external pinned reference from the NeuralTFR source checkout. It is not re-estimated by this project: https://doi.org/10.1016/S0140-6736(24)00550-6
6. **FertilityForecastStack:** a horizon-banded, country-balanced quantile ensemble of NeuralTFR, PooledSplineQR and ABM v0.2. It learns non-negative weights only from observed outcomes earlier than the forecast origin and records one-/two-model fallback rows separately. See [the stack specification and validation](docs/fertility_forecast_stack.md).

**Scientific governance:** [ROADMAP.md](ROADMAP.md) is the authoritative research roadmap and required review checklist; [the audit findings register](docs/audit_findings.md) records unresolved methodological weaknesses and acceptance criteria. Every material change must update both.

**Methodology:** see [the model comparison framework](docs/five_model_comparison_methodology.md) for reference-model definitions, forecast origins, central functionals, uncertainty interpretation and valid comparison scopes; see [FertilityForecastStack](docs/fertility_forecast_stack.md) for the learned ensemble.

**2026 live births monitor:** [2026 births versus UN WPP2024](docs/2026_births_vs_un_wpp2024.md) records official partial-year national observations, transparent annualized estimates where supportable, and the frozen UN medium-variant benchmark. It explicitly does not claim a worldwide 2026 actual before national reporting is complete.

**ABM population-stock correction:** [controlled before/after results](reports/pilot/r0-02-stock-exposure-correction.md) compare the pre-R0-02 and stock-based ABM on the same 225 five-country historical cells. The correction fixes stock/exposure semantics but has not improved point accuracy on that diagnostic pilot; interval coverage remains poor. Previous ABM score tables are archived baselines until full-country and long-run validation completes.

## Get started

```bash
git clone https://github.com/ovodilen/FertilityForecastLab.git
cd FertilityForecastLab
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:      source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
```

See the latest [main-branch Python test workflow](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52934835660) for the current result. The historical test count and run IDs in older report snapshots are not the current CI status.

## Real data and reproducibility

The project downloads official WPP2024 single-age ASFR, female population stocks, female person-year exposure and female mortality data. Its pipeline streams selected columns and records SHA-256 hashes. The 19 January 2026 Togo revision is applied to its published population-exposure series; it does not silently overwrite the separate WPP population-stock series. The UN says Togo fertility and mortality rates were unchanged in that update. Official note: https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf

The tracked processed data include the WPP2024 panel (3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100), the empirical-TFR panel (15,907 observed country-years for 230 territories), and HSE Russian Fertility Database period series (1946–2023). Source manifests and hashes are retained alongside the normalized data.

For Russia, the project also includes a **local-only NES/RusFMD importer** (`scripts/import_nes_fermort.py`). Because the NES agreement prohibits publication or transfer of the observations, raw and normalized NES files are not committed. The importer keeps region and sex codes unchanged; NES central death rates (mₓ) are not treated as WPP/ABM death probabilities (qₓ). See [the Russia data-source notes](docs/russia_data_sources.md).

```bash
python scripts/download_wpp.py --out data/raw/wpp2024
python scripts/prepare_wpp.py --input data/raw/wpp2024
```

NeuralTFR is kept as an external dependency, not copied or relicensed:

```bash
git clone https://github.com/FaMori/NeuralTFR.git external/NeuralTFR
git -C external/NeuralTFR checkout 376fb7611a368f9e79d739a36612981cc35e77d7
``` 

## NeuralTFR: обновлённое обучение на данных до 2025 года

PR [#24](https://github.com/ovodilen/FertilityForecastLab/pull/24) принят в `main`. Новая версия сохраняет архитектуру NeuralTFR, но обучает веса с нуля на исходной панели, наблюдениях HFC и национальных годовых TFR за 2024–2025 годы. Модель использует origin=2025 и строит прямой прогноз на 2026–2040 годы; используются десять независимых seed (1234–1243).

- Описание источников, ограничений, фильтров и воспроизведения: [docs/neuraltfr_data_refresh.md](docs/neuraltfr_data_refresh.md).
- Национальные годовые TFR за 2024–2025: [data/sources/fertility_national_2025_tfr.csv](data/sources/fertility_national_2025_tfr.csv).
- Частичные оперативные индикаторы 2026 года: [data/sources/fertility_2026_partial.csv](data/sources/fertility_2026_partial.csv). Они не подменяют полный календарный TFR.
- Полный обучающий запуск с HFC и национальными дополнениями завершился успешно: [GitHub Actions run 52635216029](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52635216029). Обновление в PR #30 дополнительно обучает PooledSplineQR кодом авторов на той же панели origin=2025 и сравнивает две прямые траектории 2026–2040; этот запуск ещё предстоит выполнить.

**Где хранятся веса.** Десять обученных checkpoint-файлов находятся непосредственно в Git-репозитории в каталоге [`models/neuraltfr-2025/`](models/neuraltfr-2025/):
`forecast_2025_s1234.pt` … `forecast_2025_s1243.pt`. Каждый файл имеет размер 12,357 байт. Рядом расположен `checkpoint_sha256.json` с SHA-256 всех десяти файлов. Контрольные суммы проверены сравнением с файлами обучающего артефакта: все десять совпали. Резервный Actions Artifact: [neuraltfr-refresh-2025-91ce3af…](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52635216029/artifacts/18193732339), срок хранения 90 дней.

Сырые HFC-архив, извлечённые HFC-записи и объединённая обучающая панель в Git не публикуются из-за условий перепубликации HFC. В Git хранятся сами обученные параметры и их контрольные суммы; прогнозы, run metadata и агрегированный source audit находятся в Actions Artifact.

Важно: при origin=2025 прогнозируются только территории с подходящей наблюдаемой историей, заканчивающейся фактом за 2025 год. Это не автоматически прогноз для всех 237 территорий WPP. Покрытие будет указано по фактическому файлу прогнозов; сравнение forecast vintage с origin=2023 само по себе не доказывает улучшение точности.


## ABM v0.2: compressed person-state microsimulation

> **Implementation-version warning:** historical pilot, historical full-country, WPP2024 and 2100 ABM tables in this README and linked reports were generated by earlier ABM versions. Most predate both the R0-02 stock/exposure correction and R0-03 person-count event model; they are retained as audit baselines and must not be interpreted as validation results for current main.

> **Current code status:** R0-02 and R0-03 implementations are merged (PRs #47–#50); phase-one R0-04 nested initial-state/process uncertainty is merged (PR #52). These are implementation milestones, not scientific acceptance. The 8/16/32/64/128 prototype experiment, full-country historical backtest, 237-area 2100 scenario and 50×20 nested uncertainty run are running on main; see [STATUS.md](STATUS.md) for run IDs and outcomes.

The current ABM implementation initializes women from WPP single-age population stocks, keeps person-year exposure separate, and approximates simulated annual exposure using the stock and age-specific `qx`. This uses a uniform-within-year mortality assumption and does not model migration. Historical ABM result tables below predate the R0-02/R0-03 corrections (population-stock initialization and person-count event draws); they remain archived audit baselines and are not validation results for the current candidate.

Each row in the ABM state table records an integer number of real women sharing one sampled latent state. `agents_per_age` controls the number of latent-state prototypes, not the number of people exposed to birth/death events; each represented woman has unit weight. Birth and survival counts are sampled with binomial events over the actual integer people in each compressed state group, then identical states are recompressed. The initial latent-state population is sampled once per country/origin and reused across event replicates, so process-only intervals condition on that sampled state. PR #52 adds nested outer state draws and inner process replicates; the between-state component is currently induced by generic global synthetic priors and an approximate parity initializer, not an empirically calibrated posterior for a country's true initial composition.

Ordinary pilot/source-comparison outputs still report process-only intervals conditional on one fixed latent-state population; they are not total predictive intervals. The [ABM uncertainty decomposition protocol](docs/abm_uncertainty_decomposition.md) defines the nested initial-state/process/parameter/data/migration/structure uncertainty and calibration gates. The phase-one nested engine now adds prior-induced between-state sensitivity, but parameter/hyperprior, measurement/data-vintage, migration and structural uncertainty remain open (R0-04).

The phase-one nested engine is implemented in [`scripts/run_abm_nested_uncertainty.py`](scripts/run_abm_nested_uncertainty.py) and automated by [the nested-uncertainty workflow](.github/workflows/abm-nested-uncertainty.yml). It separates within-state process variance from between-state variation under the current synthetic priors. Because those priors and the Poisson-like parity initializer are not calibrated to country-specific microdata, the between-state term is currently a prior-sensitivity diagnostic—not a validated estimate of uncertainty in the real starting population. Parameter/hyperprior, source/vintage, migration and structural uncertainty remain open.

Prototype-resolution sensitivity is implemented in [`scripts/run_abm_prototype_sensitivity.py`](scripts/run_abm_prototype_sensitivity.py) and runs automatically in [the ABM prototype-sensitivity workflow](.github/workflows/abm-prototype-sensitivity.yml). It checks 8, 16, 32, 64 and 128 latent-state prototypes on a shared historical cohort; the results are required before R0-03 can be closed.

Age-parity initialization can optionally use registered [HFD input data](docs/hfd_parity_initialization.md). The importer requires an explicit HFD `PopName`→WPP ISO3/Area mapping, validates same-origin 1 January age-parity totals, and writes only to git-ignored `data/local/hfd/`. No licensed HFD files are stored in the repository or public CI. Countries without a same-year local input remain explicitly marked as Poisson-parity fallback; F-03 is not scientifically closed until coverage and forecast sensitivity are evaluated.

The HFD importer requires an exact same-calendar-year 1 January parity snapshot by default; it does not apply an older census distribution to a later WPP stock without a cohort-transition model. The mapping from HFD `PopName` to WPP ISO3 is explicit, never inferred.

The first matched five-country person-count pilot improves point error but produces nearly degenerate process-only intervals; this is not yet a usable probabilistic forecast. See [R0-03 results and uncertainty diagnosis](reports/pilot/r0-03-person-count-events.md).

Agent attributes for education, income, housing and reproductive behaviour still use explicit latent priors, not harmonized microdata estimates. The current ABM does not yet include male/couple matching, detailed kinship networks, migration or endogenous macro-social transitions. Its intervals cover stochastic agent events conditional on fixed priors and model structure, not full demographic forecast uncertainty.

## Historical 15-year backtest: archived pre-R0-02/R0-03 weighted-representative baseline

This archived v0.2 pilot used WPP2024 and recorded upstream NeuralTFR/BayesTFR forecasts at origins 1995, 2000 and 2006. Its ABM used the older weighted-representative event implementation (and predates the full R0-02/R0-03 corrections), with 10 stochastic replicates and 32 weighted representatives per single age. All three methods were scored on the same **225 observed country-origin-year cells** across five countries. These metrics are preserved for historical audit and must not be attributed to the current ABM.

| Model | MAE ↓ | RMSE ↓ | sMAPE ↓ | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | **0.2092** | **0.3227** | **8.06%** | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2828 | 0.3549 | 13.84% | 50.7% | 63.1% |

NeuralTFR has the lowest point errors in this diagnostic sample. ABM's pooled MAE is effectively equal to BayesTFR (0.282842 vs 0.282837) and its RMSE is lower, but its sMAPE and interval scores are worse. Under the archived independent country-origin seed scheme, ABM coverage was only 50.7% for nominal 80% intervals and 63.1% for nominal 95% intervals. No pairwise point-error advantage is statistically established after Holm correction; there are only five independent country clusters. The new seed allocation also changes the 10-replicate median materially relative to the former shared-seed baseline, so a nested 10/50/100/250/500 replicate experiment is now running to quantify Monte Carlo stability.

**IHME GBD 2021 is not included in this 1995/2000/2006 historical backtest.** Its published reference forecast has origin 2021; using its retrospective estimates for those earlier origins would introduce look-ahead bias. GBD is included separately in the long-run comparison from its published 2021 origin.

Archived pre-R0-02/R0-03 independent-seed WPP pilot and artifact (29 December 2026): https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421 (artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421/artifacts/18185735741). The former shared-seed pilot at run 52599369485 is retained as a sensitivity baseline.

Detailed results, scores by origin, country MAE and paired tests: [v0.2 representative-agent report](reports/pilot/v0.2-representative-agent-results.md). The earlier ABM v0.1 report is retained as a superseded audit baseline. See the [current R0-03 Russian HSE/WPP four-variant source-sensitivity report](reports/russia-abm-2036/README.md) and its [run manifest](reports/russia-abm-2036/run_manifest.json). The older [pre-R0-02/R0-03 Russian comparison](docs/russia-abm-source-sensitivity.md) is retained only as an audit baseline. Neither source-sensitivity experiment is an accuracy ranking.

## Modern-vintage WPP2024 benchmark — five external methods plus the stack

The five-reference-method WPP2024 benchmark completed on [workflow run 52812364455](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52812364455). The current benchmark workflow adds FertilityForecastStack as a sixth evaluated method. It builds historical NeuralTFR/PooledSplineQR/ABM forecasts, fits horizon-specific weights with a strict target-year cutoff, and reports the stack on the same six-method common cohort. The six-method numerical results are produced by the next successful main-branch run; the earlier five-method artifact remains an archived reference, not a six-model result.

The primary evaluation is 2024; 2024–2025 is an extended window, with 2025 treated as sparse/descriptive. The extended benchmark uses the exact common country-year cohort across all six methods when the stack is present. ABM, NeuralTFR, PooledSplineQR, BayesTFR and FertilityForecastStack use forecast origin 2023; IHME GBD uses its published origin 2021. Thus it is aligned by calendar year, but not by identical information cutoff.

The report includes MAE, RMSE, sMAPE, bias, five-quantile pinball losses where available, 80%/95% interval coverage and Winkler scores where defined, exposure-weighted MAE, country-cluster bootstrap intervals, Wilcoxon tests and Holm correction. IHME publishes 95% bounds only, so no 80% interval is inferred. Its country-year forecasts and country-level scores are not uploaded; only aggregate IHME metrics and paired aggregate comparisons are published.

The earlier three-model numbers in [the WPP2024 report](docs/wpp2024-latest-results.md) are retained as an archived baseline, **not** as the result of this five-model rerun. The detailed source, vintage and uncertainty caveats are documented there.

## Full-country historical backtest — completed four-model comparison

The full-country backtest completed successfully: [workflow run 52711393275](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52711393275). The strict common cohort contains **210 ISO3 areas and 8,100 observed country-origin-year cells** across origins 1995, 2000 and 2006. All four models—ABM v0.2, NeuralTFR, PooledSplineQR and BayesTFR—are scored on these same cells.

| Model | MAE ↓ | RMSE ↓ | sMAPE ↓ | Coverage 80% | Coverage 95% | Winkler 95 ↓ |
|---|---:|---:|---:|---:|---:|---:|
| ABM v0.2 | 0.2858 | 0.4098 | 11.81% | 60.2% | 71.4% | 3.7734 |
| NeuralTFR | 0.2494 | 0.3734 | 9.72% | 81.2% | 95.6% | **1.6244** |
| PooledSplineQR | **0.2454** | **0.3697** | **9.56%** | 81.2% | 96.0% | 1.6890 |
| BayesTFR | 0.2847 | 0.4523 | 10.65% | 80.1% | 94.1% | 1.8211 |

PooledSplineQR and NeuralTFR are effectively tied on point accuracy; their MAE difference is not statistically significant after Holm correction. NeuralTFR has the best 95% interval score. BayesTFR has relatively good unconditional quantile calibration despite weaker point error. ABM's intervals materially under-cover, especially at long leads.

The automatically generated detailed report includes female-exposure-weighted scores, by-origin and by-lead metrics, fertility-band strata, quantile calibration, country-level summaries and input SHA-256 values. Its GitHub workflow run [52717369269](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52717369269) completed successfully and reproduced the pooled metrics.

Full report: [four-model historical comparison](docs/global-historical-four-model-results.md). Detailed analysis protocol: [docs/detailed_backtest_analysis.md](docs/detailed_backtest_analysis.md). The earlier three-model shared-seed tables remain in [the archived historical report](docs/global-historical-results.md); they are not the current four-model results.

**Scope warning:** this historical backtest excludes IHME GBD 2021 because its published forecast origin is 2021 and cannot be inserted into 1995/2000/2006 without look-ahead. IHME is included in the separate modern and long-run comparisons. The historical benchmark is origin-cut using current revised sources, not an exact archived real-time-vintage reconstruction.

## Long-run scenario: forecast years 2022–2100 (origins 2021 and 2023)

The long-run workflow compares five published/modelled paths through 2038: ABM and BayesTFR from origin 2023, the published NeuralTFR and PooledSplineQR direct forecasts through 2038 (origin 2023), and the IHME GBD 2021 Reference forecast from origin 2021 through 2100. Because GBD has a different information cutoff, the five-way comparison is calendar-year aligned for 2024–2038 but is not a same-origin backtest. From 2039 onward, only ABM, BayesTFR and GBD have direct forecasts; NeuralTFR and PooledSplineQR are not silently extrapolated.

The IHME source and country-year forecast rows remain in the pinned external checkout and ephemeral workflow files. IHME-derived public report content and artifacts are limited to aggregate comparisons under IHME's non-commercial use and attribution terms; the source file and country-year GBD forecast table are not redistributed. The same artifact may separately contain the other methods' own forecast outputs.

The earlier independent-seed long-run run [52615346534](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346534) failed before producing final posterior diagnostics. The current resumable main-branch run is [52698202272](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52698202272): preparation passed and the first Phase-II BayesTFR chunk is running. PR #30 adds the five-way method integration but is not merged while this expensive MCMC run remains active. Final 2100 quantiles and the five-/three-method aggregate comparisons are not yet available. The long-run workflow and aggregate report are reproducible from the pinned sources. See [the long-run scenario protocol](docs/long_run_scenario.md) and [the data-source/licensing notes](docs/data_sources.md).

## Evaluation limits

Historical inputs use current WPP2024 and current empirical-TFR data vintages. Cutting observations at an origin prevents future-year value leakage, but does not recreate exact statistical revisions available to forecasters in 1995, 2000 or 2006; this is not a strict real-time vintage backtest.

Five countries are not representative of the global country distribution. The full-country benchmark is underway; behavioural calibration against individual survey data is still needed before claiming parity with NeuralTFR or BayesTFR.

See [STATUS.md](STATUS.md), [docs/model_specification.md](docs/model_specification.md), [docs/evaluation_protocol.md](docs/evaluation_protocol.md) and [docs/long_run_scenario.md](docs/long_run_scenario.md).

## Sources and licences

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR
- IHME GBD 2021 fertility study: https://doi.org/10.1016/S0140-6736(24)00550-6

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to provider terms. IHME GBD data are subject to IHME's non-commercial user agreement and cannot be redistributed as raw or country-year data files; see LICENSE and docs/data_sources.md.

## Global demographic and social database for FertilityFusionNet

The first FFN data-engine implementation builds a source-aware DuckDB database from UN WPP2024 single-age population, births, deaths, exposure, mortality and fertility indicators; the project's empirical TFR panel; and a curated set of annual World Bank social/economic/health indicators. Single-age data use a compact wide schema with separate male/female/both columns; derived tables provide five-year age pyramids and birth-cohort population trajectories.

- Data-source inventory, current implementation status, schema, licence controls and build instructions: [docs/demographic_database.md](docs/demographic_database.md).
- Machine-readable source register: [configs/demographic_source_catalog.json](configs/demographic_source_catalog.json).
- Build locally with python scripts/build_demographic_database.py.
- The monthly GitHub Actions workflow publishes the DuckDB database to the persistent GitHub Release fertility-demography-latest and also keeps a 90-day Actions artifact. Download instructions are tracked in data/database/README.md; the binary database is kept out of Git history because it is over 300 MB.

The intake preserves model-estimate versus projection status and separates direct predictors from fertility target proxies that must be lagged. WHO, UNICEF, UNESCO, ILOSTAT, family-planning, UNDP, OECD, WIID, Eurostat and registered microdata sources are catalogued for subsequent adapters; they are not represented as already downloaded.


## FFN model-ready training panel

The source-aware feature database is transformed into country × forecast-origin × horizon training examples by [`scripts/build_training_panel.py`](scripts/build_training_panel.py). See [`docs/training_panel.md`](docs/training_panel.md) for the leakage rules, feature families, validation scheme and local commands. Generated Parquet files are kept out of Git and published as a reproducible Actions artifact.


## FertilityFusionNet: собственная многопоточная нейросетевая модель

Помимо сравнения внешних моделей, проект добавляет собственную архитектуру FFN: свёрточный энкодер возрастного профиля ASFR/qx, энкодер демографической пирамиды, социально-экономический контекст и GRU+attention для истории когорт по Lexis. Декодер прогнозирует изменение TFR относительно последнего наблюдаемого уровня; этот persistence-уровень прибавляется обратно, а квантильный прогноз на 1–15 лет ограничивается снизу нулём (2.5%, 10%, 50%, 90%, 97.5%). Нулевое изменение точно соответствует persistence baseline.

Панель данных для неё создаётся командами из раздела [training panel](docs/training_panel.md). Спецификация модели, temporal split, baseline и cohort-encoder ablation описаны в [FertilityFusionNet](docs/fertility_fusion_net.md).

Для обучения устанавливается дополнительная зависимость PyTorch:
~~~bash
pip install -e ".[dev,training]"
python scripts/train_fertility_fusion_net.py --panel-dir data/training --output-dir models/fertility-fusion-net/full
python scripts/train_fertility_fusion_net.py --panel-dir data/training --output-dir models/fertility-fusion-net/static-only --static-only
~~~

Полная модель обязательно сравнивается с persistence baseline (последний доступный TFR) и matched static-only ablation без когортного энкодера. Веса считаются научно валидированными только после проверки temporal test и country-held-out test; само появление checkpoint не означает улучшения качества.


## FertilityForecastStack: a model selected by validation, not by architecture

FertilityFusionNet remains the project's own neural architecture, but its latest ablation does not show that the cohort/Lexis branch improves accuracy over the simpler static-only variant. The first empirical accuracy candidate is therefore a different approach: a leakage-safe ensemble of NeuralTFR, PooledSplineQR and ABM v0.2.

The stack learns separate non-negative simplex weights for 1–5, 6–10 and 11–15-year leads. A country-balanced MAE objective is regularized toward equal weights. Training uses only historical forecasts whose actual target year is strictly earlier than the deployment origin. At inference, missing base forecasts are handled by renormalizing weights over the available methods; provenance is stored per row.

The initial rolling-origin results improved MAE and RMSE over each individual component at origins 2000 and 2006. In a separate deterministic 20% country holdout (43 countries excluded from weight fitting), the stack was competitive but its paired 95% country-cluster intervals still overlap zero against both NeuralTFR and PooledSplineQR. The 2024 check also shows only a small MAE gain over NeuralTFR, with overlapping country-cluster uncertainty. The ensemble is a research candidate, not yet a demonstrated universal winner.

Full method, weights, validation tables and limitations: [FertilityForecastStack specification](docs/fertility_forecast_stack.md). The WPP2024 workflow also emits the weight manifest, fallback coverage, rolling-origin scores and 5,000-replicate country-cluster bootstrap results.
