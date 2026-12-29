# Long-run fertility scenario protocol (2023–2100)

## Purpose

This scenario compares the paths that can actually be produced by each method from a common 2023 origin. It is deliberately **not** described as a three-way validated forecast to 2100:

- BayesTFR is fitted with the official R package and produces posterior trajectories through 2100.
- The fertility-focused ABM reconstruction produces stochastic trajectories through 2100 and uses WPP2024 Medium female mortality after 2023.
- The published NeuralTFR model has a 15-year horizon. Its recorded 2023 forecast is imported directly and ends in 2038. No extrapolated NeuralTFR path is fabricated for 2039–2100.

## Inputs and vintage

The workflow downloads the current WPP2024 single-age files and applies the UN 19 January 2026 Togo population-exposure correction. The observed empirical TFR panel is built from the pinned NeuralTFR input data. The BayesTFR historical input is cut at 2023 and uses annual country-year medians, with only internal gaps interpolated and country-specific last.observed.

The scenario starts with the 2023 WPP female single-age exposure and 2023 female mortality schedule. Future mortality is supplied explicitly from WPP2024 Medium life-table values. The ABM's future fertility age profile is generated from its calibrated 2023 age schedule and damped age-specific trend; future observed TFR values are not used.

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

## NeuralTFR

The workflow uses the recorded 2023 direct forecast from the pinned upstream commit 376fb7611a368f9e79d739a36612981cc35e77d7, file results/neuraltfr/forecast_predictions.parquet. The original ten-seed ensemble is preserved by the upstream output. The importer takes the test rows, balanced country cohort and five reported quantiles. Its direct output is 2024–2038.

An optional recursive NeuralTFR extension could be a separate sensitivity analysis, but must be labelled as recursive extrapolation outside the published/trained horizon and is not included in the model comparison.

## Agent-based model

The ABM starts with weighted representative female agents at 2023 and runs for every one of the 237 ISO3 areas mapped in the pinned WPP2024 panel. It uses:

- 20 independent stochastic replicates;
- 32 representative agents per single age (a compute-budget setting, not a population count);
- the 2023 WPP female exposure and mortality schedule;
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
- forecasts/longrun/all_models_2023.csv
- milestone quantiles at 2038, 2050, 2075 and 2100;
- WPP and empirical input hashes;
- BayesTFR phase diagnostics, version and R session details.

The ABM produces trajectories for all 237 WPP areas. At 2038, compare methods only on their common country cohort and available direct forecast rows. At 2050, 2075 and 2100, compare ABM and BayesTFR scenarios only. The NeuralTFR column is intentionally absent after 2038; do not extend it silently. The seven WPP-ASFR fallback trajectories must be identified separately and must not be described as empirically calibrated.

## Interpretation

This is a deterministic-origin scenario with stochastic/model intervals, not a validated 77-year accuracy test. A long-run comparison should focus on scenario divergence, plausibility, sensitivity to assumptions and uncertainty width—not a winner label based on the 2100 median.
