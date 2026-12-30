# Fertility Forecast Lab

**Reproducible comparison of agent-based fertility microsimulation, pooled spline quantile regression, NeuralTFR, BayesTFR and IHME GBD 2021.**

This repository implements and compares five approaches:

1. **Agent-based model (ABM):** fertility-focused reconstruction of the high-level design in Makarov et al. (2023). It is not the authors' original simulator; the paper does not publish the exact birth-decision equations, fitted parameters, micro-population or original source code.
2. **NeuralTFR:** published GRU encoder-decoder model and recorded forecasts, used as an external pinned reference: https://github.com/FaMori/NeuralTFR
3. **PooledSplineQR:** the authors' pooled spline quantile-regression baseline, using shared coefficients across countries. Historical and 2023-origin forecasts are imported from the pinned NeuralTFR repository; the direct origin-2023 horizon ends in 2038. The 2025 refresh workflow also fits the same pinned implementation on the exact refreshed panel used by NeuralTFR-2025, producing a same-origin forecast for 2026–2040: https://arxiv.org/abs/2605.23858
4. **BayesTFR:** Bayesian hierarchical fertility forecasting model implemented by the R package used in the UN projection framework: https://cran.r-project.org/package=bayesTFR
5. **IHME GBD 2021:** the Global Burden of Disease fertility model's published Reference-scenario forecast, used as an external pinned reference from the NeuralTFR source checkout. It is not re-estimated by this project: https://doi.org/10.1016/S0140-6736(24)00550-6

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

GitHub Actions passes **64 Python tests** on `main`: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346505

## Real data and reproducibility

The project downloads official WPP2024 single-age ASFR, female population exposure and female mortality data. Its pipeline streams selected columns, records SHA-256 hashes, and applies the UN **19 January 2026 Togo population-exposure update**; the UN says fertility and mortality rates were unchanged in that update. Official note: https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf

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


## ABM v0.2: representative-agent events

Each row in the ABM state table records an integer number of representative agents and a separate per-agent expansion weight. Births and survival are sampled at representative-agent level; the weights translate simulated events into represented population counts. Compression merges agents only when both their simulated states and unit weights agree. This corrects the former aggregate-population draw, which suppressed simulation uncertainty.

Agent attributes for education, income, housing and reproductive behaviour still use explicit latent priors, not harmonized microdata estimates. The current ABM does not yet include male/couple matching, detailed kinship networks, migration or endogenous macro-social transitions. Its intervals cover stochastic agent events conditional on fixed priors and model structure, not full demographic forecast uncertainty.

## Historical 15-year backtest: current independent-seed v0.2 results

The v0.2 historical pilot uses WPP2024 and the recorded upstream NeuralTFR/BayesTFR forecasts at origins 1995, 2000 and 2006. The ABM is run for China, India, Nigeria, Russia and the United States, with 10 stochastic replicates and 32 representatives per single age. All three methods are scored on the same **225 observed country-origin-year cells** across these five countries.

| Model | MAE ↓ | RMSE ↓ | sMAPE ↓ | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | **0.2092** | **0.3227** | **8.06%** | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2828 | 0.3549 | 13.84% | 50.7% | 63.1% |

NeuralTFR has the lowest point errors in this diagnostic sample. ABM's pooled MAE is effectively equal to BayesTFR (0.282842 vs 0.282837) and its RMSE is lower, but its sMAPE and interval scores are worse. Under the current independent country-origin seed scheme, ABM coverage is only 50.7% for nominal 80% intervals and 63.1% for nominal 95% intervals. No pairwise point-error advantage is statistically established after Holm correction; there are only five independent country clusters. The new seed allocation also changes the 10-replicate median materially relative to the former shared-seed baseline, so a nested 10/50/100/250/500 replicate experiment is now running to quantify Monte Carlo stability.

**IHME GBD 2021 is not included in this 1995/2000/2006 historical backtest.** Its published reference forecast has origin 2021; using its retrospective estimates for those earlier origins would introduce look-ahead bias. GBD is included separately in the long-run comparison from its published 2021 origin.

Current independent-seed WPP pilot and artifact (main, 29 December 2026): https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421 (artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421/artifacts/18185735741). The former shared-seed pilot at run 52599369485 is retained as a sensitivity baseline.

Detailed results, scores by origin, country MAE and paired tests: [v0.2 representative-agent report](reports/pilot/v0.2-representative-agent-results.md). The earlier ABM v0.1 report is retained as a superseded audit baseline. See [the Russian HSE/WPP fertility-source sensitivity report](docs/russia-abm-source-sensitivity.md) for a controlled four-variant ABM comparison through 2036. It is a source-sensitivity experiment, not an accuracy ranking.

## WPP2024 latest-release benchmark — prior shared-seed baseline; rerun in progress

The previously completed three-method comparison (run 52599369534) is a pre-independent-seed baseline. A fresh WPP2024 evaluation with the current country-origin-replicate seed scheme is running at [run 52615346311](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346311); until it completes, the old numerical values below should be read as historical baseline results, not current-seed performance. The comparison evaluates the published WPP2024 BayesTFR trajectory, NeuralTFR's 10-seed forecast ensemble and ABM v0.2 from origin 2023. The 2024 primary common cohort contains 69 countries. NeuralTFR has the lowest MAE (0.0986) and sMAPE (5.13%); ABM has a slightly lower RMSE (0.1802 vs 0.1843). The country-paired comparison does not establish a significant MAE difference between ABM and NeuralTFR after Holm correction. BayesTFR's MAE is 0.1774 on this cohort.

Only 70 observed country-year records are available for 2024 and 10 for 2025; the three-model common cohort retains 69 and 9 respectively. The 2025 sample is sparse and is not the primary basis for conclusions. The report documents the distinct central-forecast and interval constructions, revised-input vintage limitation, and the exact multiple-testing procedure.

Detailed methodology and archived results: [WPP2024 latest-release benchmark](docs/wpp2024-latest-results.md). Prior shared-seed run and artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534. Current independent-seed rerun: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346311.

This is a three-method modern-vintage benchmark, not the four-method global historical backtest: IHME GBD 2021 has a different forecast origin and is handled in the separate long-run scenario.

## Full-country historical backtest — prior shared-seed baseline; rerun in progress

The previous global ABM v0.2 backtest (run 52604584496) completed successfully for all 237 WPP areas using the former shared-seed allocation. A rerun with independent country-origin-replicate streams is now in progress at [run 52615346422](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346422). The metrics below remain the archived pre-change, three-model baseline and will be superseded when the rerun completes. The strict three-model intersection contains **210 ISO3 areas and 8,100 observed country-origin-year cells** across origins 1995, 2000 and 2006 (15-year horizons). All three methods were scored on the same cells. The updated workflow now adds PooledSplineQR as a fourth historical method; the new four-model common cohort and scores are pending its rerun.

On the pooled common cohort, NeuralTFR leads with MAE **0.2494**, RMSE **0.3734** and sMAPE **9.72%**. BayesTFR and ABM have nearly identical MAE (0.2847 vs 0.2849), but BayesTFR has lower sMAPE and substantially better interval coverage. ABM's 80% and 95% intervals cover only **61.3%** and **72.3%** of observed outcomes, respectively. NeuralTFR has coverage of 81.2% and 95.6%; BayesTFR 80.1% and 94.1%.

The country-paired analysis also favours NeuralTFR over both alternatives. It does **not** establish a clear mean-MAE advantage of ABM over BayesTFR: the bootstrap CI for the equal-country mean difference includes zero, while the Wilcoxon signed-rank test addresses a different location parameter. The archived run's additional lead-wise diagnostic shows why interval calibration deserves priority: MAE grows from 0.1678 at lead 1 to 0.4605 at lead 15, while mean 80% interval width barely changes (0.5377 to 0.5409); 80% coverage falls from 84.3% to 42.7%. These are old shared-seed results and the independent-seed rerun must confirm whether the pattern persists. The detailed report explains the weighting estimands, paired-test interpretation and horizon diagnostics.

Detailed results and limitations: [archived full-country historical benchmark](docs/global-historical-results.md). The supplementary exposure-weighted, lead-wise and quantile-calibration analysis is documented in [detailed backtest analysis](docs/detailed_backtest_analysis.md) and generated from a completed four-model artifact by `scripts/analyze_global_backtest_detail.py`. Prior shared-seed run and artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496. Current independent-seed rerun: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346422.

This is an origin-cut pseudo-real-time backtest, not a fully vintage-matched evaluation: current revised WPP2024 and empirical histories are clipped at each origin; NeuralTFR, PooledSplineQR and BayesTFR are recorded upstream forecasts. IHME GBD 2021 is excluded because its published forecast origin is 2021, so it cannot be fairly inserted into the 1995/2000/2006 backtest; it is assessed separately in the long-run multi-origin scenario. The ABM uses only 10 stochastic replicates, and its intervals omit behavioural-parameter and structural uncertainty. The results do not establish parity with NeuralTFR.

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
