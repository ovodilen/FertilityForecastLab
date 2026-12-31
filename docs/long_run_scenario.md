# Long-run fertility scenario protocol (origins 2021/2023; forecasts 2022–2100)

## ABM implementation-vintage note

The previously published long-run ABM artifact was produced before both the R0-02 stock/exposure correction and the R0-03 person-count event correction. It initialized weighted representatives from WPP female exposure and sampled birth/death events at representative level. The stock-based R0-02 implementation fixes the initial population measure; the R0-03 candidate additionally draws events over the integer people assigned to compressed latent states. Existing 2023–2100 ABM results are archived audit baselines until the scenario is rerun with the candidate and reviewed. Do not mix the prior trajectory with forecasts from either corrected implementation.

## Purpose

This scenario compares five published/modelled paths through 2038; it is deliberately **not** a same-origin validated forecast contest to 2100:

- BayesTFR is fitted with the official R package and produces posterior trajectories from origin 2023 through 2100.
- The fertility-focused ABM reconstruction produces stochastic trajectories from origin 2023 through 2100 and uses WPP2024 Medium female mortality after 2023.
- The published NeuralTFR model has a 15-year horizon. Its recorded 2023 forecast is imported directly and ends in 2038. No extrapolated NeuralTFR path is fabricated after 2038.
- **PooledSplineQR** is the pooled spline quantile-regression baseline from the NeuralTFR paper. Its recorded direct forecast from origin 2023 is imported from the same pinned upstream revision and ends in 2038. It uses shared country-level coefficients, the current TFR level and recent annual changes, spline hinges at predictor deciles, and a second-difference penalty across forecast years. The 2023-origin scenario imports the authors’ recorded output without refitting it; the separate origin-2025 same-panel refit is documented in `docs/neuraltfr_data_refresh.md` and is not substituted into this scenario.
- IHME GBD 2021 supplies its published Reference-scenario forecast from origin 2021 through 2100. It is not re-estimated by this project.

## Inputs and vintage

The workflow downloads the current WPP2024 single-age files and applies the UN 19 January 2026 Togo population-exposure correction. The observed empirical TFR panel is built from the pinned NeuralTFR input data. The BayesTFR historical input is cut at 2023 and uses annual country-year medians, with only internal gaps interpolated and country-specific last.observed.

The scenario initializes female agents from the 2023 WPP single-age female population stock and uses the 2023 female mortality schedule. Future person-years are estimated from simulated stocks and age-specific `qx` using a uniform-within-year mortality approximation. Future mortality is supplied explicitly from WPP2024 Medium life-table values. The ABM's future fertility age profile is generated from its calibrated 2023 age schedule and damped age-specific trend; future observed TFR values are not used.

## BayesTFR

The official R package is installed from CRAN and run with WPP2024 location data. The configuration is aligned with the historical BayesTFR re-estimation used in the NeuralTFR paper repository:

| Setting | Value |
|---|---:|
| R package | bayesTFR 7.4-5 expected (actual version recorded) |
| WPP data | 2024 |
| Annual data | Yes |
| Forecast origin | 2023 |
| End year | 2100 |
| Phase II | 3 chains, 65,000 iterations, thin 1 |
| Phase III | 3 chains, 55,000 iterations, thin 10 |
| Burn-in | 5,000 for each phase |
| Posterior trajectories | 2,000 |
| Seed | 1234 |
| Parallel chains | snowFT |

Both phase diagnostics, the package version and R sessionInfo are retained with the artifact. A completed forecast is not accepted as scientifically sound merely because the package returned a CSV: inspect convergence diagnostics before using its posterior summaries.

Official references: https://cran.r-project.org/package=bayesTFR and https://github.com/PPgp/wpp2024.

## Resumable BayesTFR execution

The full reference configuration is unchanged: 65,000 Phase-II iterations and 55,000 Phase-III iterations **per chain**, with three chains, thinning 1/10, burn-in 5,000/5,000 and 2,000 posterior trajectories. The long-running MCMC is divided into restartable chunks solely to stay within the GitHub-hosted job time limit:

- Phase II: five chunks of 13,000 iterations per chain.
- Phase III: five chunks of 11,000 iterations per chain.

The exact iteration plan is versioned in `scripts/bayestfr_chunk.py` and guarded by `tests/test_bayestfr_chunk_plan.py`. Every chunk is a multiple of the BayesTFR 100-iteration disk buffer. The workflow stores the complete chain directory as an Actions artifact between jobs and resumes with the package's `continue.tfr.mcmc` / `continue.tfr3.mcmc` functions. At each boundary the runner reads the persisted `finished.iter` values and fails unless all three chains advanced by exactly the requested chunk. No iterations are discarded or replaced by a shorter pilot run.

Intermediate chain artifacts are retained for seven days to support workflow recovery; the final public scenario artifact remains separate and retains the documented aggregate outputs and diagnostics. The MCMC chain files are not committed to Git.

## NeuralTFR

The workflow uses the recorded 2023 direct forecast from the pinned upstream commit 376fb7611a368f9e79d739a36612981cc35e77d7, file results/neuraltfr/forecast_predictions.parquet. The original ten-seed ensemble is preserved by the upstream output. The importer takes the test rows, balanced country cohort and five reported quantiles. Its direct output is 2024–2038.

PooledSplineQR is imported only for its direct 2023–2038 forecast; it is not extrapolated beyond the 15-year horizon. Any recursive extension would be a separate sensitivity analysis and is not included in the model comparison.

## Pooled spline quantile regression

The imported output is the authors’ recorded spline baseline at the pinned NeuralTFR revision `376fb7611a368f9e79d739a36612981cc35e77d7`. The reference implementation uses `k=3` recent annual changes, nine knots per predictor at the 10th–90th deciles, five non-crossing quantiles, and a second-difference penalty `lambda=0.1` across forecast years. This project imports the stored Parquet predictions; it does not add a second implementation or retrain the upstream model. See https://arxiv.org/abs/2605.23858.

## IHME GBD 2021

The workflow reads `data/raw/gbd2021/GBD_1950_2100_TFR.CSV` from the external NeuralTFR repository pinned at `376fb7611a368f9e79d739a36612981cc35e77d7`. The source file is not copied into FertilityForecastLab. The importer keeps only Total Fertility Rate / Rate / Reference-scenario forecasts from 2022 through 2100 and maps locations to WPP ISO3 areas by normalized name, including the six documented GBD/WPP name overrides also used by upstream NeuralTFR.

- Forecast origin: **2021**.
- Reference scenario only; alternative GBD scenarios are not mixed into the baseline.
- Central estimate: IHME `val`; 95% uncertainty interval: `lower`–`upper`.
- The GBD adapter provides the 2.5% and 97.5% bounds only. It leaves 10% and 90% quantiles empty rather than inventing an 80% interval.
- The five-way comparison in 2024–2038 is aligned by calendar year and common-country intersection, but it is not origin-vintage matched: GBD has a two-year-earlier information cutoff than the 2023-origin ABM, BayesTFR, NeuralTFR and PooledSplineQR runs.

IHME use is governed by its non-commercial user agreement, not a permissive open-data licence. The raw source and country-year GBD forecast rows are not committed or uploaded as public workflow artifacts. IHME-derived public report outputs are aggregate cross-country summaries only. Artifacts may separately contain the other methods' own forecast files; no country-year GBD rows are published. Required attribution: **“Source: Institute for Health Metrics and Evaluation. Used with permission. All rights reserved.”** Do not redistribute IHME source data or imply IHME endorsement. See [data sources and licensing](data_sources.md).

## Agent-based model

The archived ABM scenario starts with weighted representative female agents at 2023 and runs for every one of the 237 ISO3 areas mapped in the pinned WPP2024 panel. It used:

- 20 independent stochastic replicates;
- 32 representative prototypes per single age (a latent-state resolution setting, not a population count; this event mechanism predates R0-03);
- the 2023 WPP female population stock and mortality schedule; future person-years are estimated internally from simulated stocks and `qx`;
- empirical-TFR harmonization through 2023 for the 230 territories with observed empirical TFR;
- unchanged WPP age-specific ASFR as an explicit fallback for ESH, FLK, LKA, PSE, SDN, VAT and WLF, which have no observed empirical TFR in the pinned source file;
- WPP2024 Medium female age-specific qx from 2024 onward;
- a damped historical age-specific fertility trend;
- agent-level birth and survival events, with each agent carrying an explicit expansion weight.

The intervals are simulation quantiles conditional on fixed behavioural priors. They do not yet include parameter-estimation uncertainty, uncertainty in latent priors, migration, partner matching, or model-structure uncertainty. Those omissions must be stated when interpreting any ABM interval.

## Common outputs

The workflow creates:

- forecasts/longrun/abm_2023.csv
- forecasts/longrun/bayestfr_2023.csv
- forecasts/longrun/neuraltfr_2023.csv (ends in 2038)
- forecasts/longrun/spline_2023.csv (PooledSplineQR; ends in 2038)
- forecasts/longrun/ihme_gbd2021_2021.csv (origin 2021; internal workflow file only)
- forecasts/longrun/all_models_multi_origin.csv (combined internally; not published as a raw country-year GBD table)
- aggregate, common-country milestone summaries and pairwise scenario differences at 2038, 2050, 2075 and 2100;
- WPP and empirical input hashes;
- BayesTFR phase diagnostics, version and R session details.

The ABM produces trajectories for all 237 WPP areas. At 2038, compare all five methods on the exact common country cohort. At 2050, 2075 and 2100, compare ABM, BayesTFR and IHME GBD on their shared country cohort. The NeuralTFR and PooledSplineQR columns are intentionally absent after 2038; do not extend either silently. The seven WPP-ASFR fallback trajectories must be identified separately and must not be described as empirically calibrated. Public report files contain aggregate summaries rather than country-level IHME rows.

## Interpretation

This is a scenario comparison with different forecast origins and uncertainty constructions, not a validated 77-year accuracy test. GBD starts from 2021 while ABM, BayesTFR, NeuralTFR and PooledSplineQR start from 2023; all five are calendar-year comparable through 2038 but not information-set matched. After 2038 NeuralTFR and PooledSplineQR are out of horizon. A long-run comparison should focus on scenario divergence, plausibility, sensitivity to assumptions and uncertainty width—not a winner label based on the 2100 median.
