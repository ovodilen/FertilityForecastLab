# WPP2024 latest-release benchmark: ABM vs NeuralTFR vs BayesTFR

**Status:** archived pre-independent-seed baseline; a rerun with the current seed scheme is in progress.  
**Workflow run:** [52599369534](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534)  
**Artifact:** [fertilityforecastlab-wpp2024-latest-backtest](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52599369534/artifacts/18182765267)

**Benchmark code revision:** `b2aa50637ac84f5b66f063a51d1b5b0a1a239c63`.  
**Current rerun:** [workflow 52615346311](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346311) on main commit `fb936c1da62bc18fefa5e77917b2a91f0d677340`, using independent deterministic country-origin-replicate streams. The results below are retained for the prior seed allocation.

## Scope and reproducibility

This is a modern-vintage forecast evaluation with origin year 2023 and observed target years 2024–2025. It compares three directly aligned forecasts:

- **ABM v0.2:** 100 stochastic simulation replicates, 32 representative agents per single age; the median across simulation replicates is the central forecast.
- **NeuralTFR:** published origin-2023 forecasts from the pinned upstream run; quantiles are aggregated by the elementwise median across 10 seeds.
- **BayesTFR / WPP2024:** published WPP2024 forecast quantiles; the point forecast is the mean trajectory.

Sources are pinned to `PPgp/wpp2024@2da7768ae64fc74105d3f9e98f9a74d37b62f99a` and `FaMori/NeuralTFR@376fb7611a368f9e79d739a36612981cc35e77d7`. The WPP file hashes are stored in the workflow artifact's `manifest.json`.

Observed TFR comes from the project's processed empirical panel. Values after origin 2023 are filtered to observed records only; projection-flagged rows are excluded by the source preparation pipeline.

## Primary results: 2024

All three models are evaluated on the same 69 country-year cells.

| Model | Countries | MAE ↓ | RMSE ↓ | sMAPE ↓ | Bias | Exposure-weighted MAE ↓ | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| NeuralTFR | 69 | **0.0986** | 0.1843 | **5.13%** | +0.0314 | **0.0631** | 73.9% | 91.3% |
| ABM v0.2 | 69 | 0.1083 | **0.1802** | 5.80% | +0.0516 | 0.0686 | 94.2% | 97.1% |
| BayesTFR (WPP2024) | 69 | 0.1774 | 0.2934 | 9.23% | +0.1017 | 59.4% | 81.2% |

Positive bias means that the central forecast is higher than the observed TFR. All three models overestimate on average in this cohort. NeuralTFR has the lowest MAE, sMAPE and exposure-weighted MAE. ABM has a slightly lower RMSE than NeuralTFR, so neither point forecast dominates across all metrics.

Exposure-weighted MAE uses female population exposure at ages 15–49 in origin year 2023 as the weights. The unweighted country-average MAE is the primary comparison; the weighted metric is secondary and changes the contribution of countries according to their reproductive-age female exposure.

### Country-paired MAE comparisons

Differences are mean country-level MAE(A) minus MAE(B); negative values favour model A.

| Comparison | Difference | Pointwise 95% bootstrap CI | Holm-adjusted p |
|---|---:|---:|---:|
| ABM − NeuralTFR | +0.0097 | [−0.0040; +0.0219] | 1.000 |
| ABM − BayesTFR | −0.0691 | [−0.1197; −0.0266] | 0.2139 |
| NeuralTFR − BayesTFR | −0.0788 | [−0.1293; −0.0360] | 0.00797 |

The resampling unit is the country. The pointwise bootstrap intervals are not multiplicity-adjusted. Holm p-values are adjusted across the complete family of 60 generated tests: five evaluation windows, four metrics (MAE, RMSE, Winkler 80 and Winkler 95), and three model pairs. Therefore, a pointwise confidence interval that excludes zero can coexist with a non-significant Holm-adjusted p-value. On the primary MAE comparison, this means the observed ABM–BayesTFR advantage is not significant after the full correction, whereas NeuralTFR outperforms BayesTFR under that correction. The ABM–NeuralTFR difference is not statistically established.

### Interval calibration

Nominal 80% and 95% coverages are 80% and 95%. In the primary cohort:

- ABM coverage is 94.2% and 97.1%: intervals are conservative / over-covering, not necessarily sharper.
- NeuralTFR coverage is 73.9% and 91.3%: slightly below nominal at both levels.
- WPP2024 BayesTFR coverage is 59.4% and 81.2%: substantial under-coverage on this cohort.

The 80% Winkler scores are 0.6995 (ABM), 0.6048 (NeuralTFR) and 0.8682 (BayesTFR); lower is better. These interval results should not be read as a clean ranking of uncertainty quality because the intervals have different constructions. ABM intervals represent simulation variation conditional on fixed behavioural priors; they omit parameter and structural uncertainty. NeuralTFR's quantile columns are medians over ten seed forecasts. WPP2024 supplies its published BayesTFR projection intervals.

## Coverage and cohort composition

| Window | Observed country-year records | Common records | Countries in common cohort |
|---|---:|---:|---:|
| Primary 2024 | 70 | 69 | 69 |
| Extended 2024–2025 | 80 | 78 | 69 |
| Sparse 2025 | 10 | 9 | 9 |

The primary analysis is consequently a 69-country subset, not a global score over all 237 WPP territories. The 2025 extension has only nine common countries and should be treated as descriptive. It is not appropriate to combine the sparse 2025 results with the primary analysis as though both years had comparable coverage.

The first successful artifact predates the new explicit cohort-audit output. The benchmark code now adds `coverage_by_country_year.csv`: one record per observed country-year in each evaluation window, booleans for whether each model has a matched forecast, the list of missing models, and a common-cohort flag. The regression test constructs an observed country-year with an ABM forecast but no NeuralTFR or BayesTFR forecasts and verifies that the row is excluded and the cause is visible. The next WPP2024 workflow artifact after merge will contain this file.

## Interpretation and limitations

1. **This is pseudo-real-time, not strict real-time.** ABM and NeuralTFR are cut off at origin 2023, but their historical inputs come from current revised datasets. They are not frozen 2023 data vintages. BayesTFR is the published WPP2024 vintage.
2. **Observed coverage is selective.** Only 70 country records are available for 2024 and 10 for 2025 in the current empirical panel. The common 69-country subset cannot be assumed representative of all 237 WPP areas.
3. **Central functionals differ.** ABM uses a median across stochastic replicates, NeuralTFR uses seed-wise forecast medians, and the WPP2024 BayesTFR point estimate is a mean trajectory.
4. **Intervals are not interchangeable.** Their calibration and sharpness need a harmonized probabilistic evaluation design; ABM's current intervals omit parameter, data-vintage and structural uncertainty.
5. **This is a three-method comparison.** IHME GBD 2021 has a different published forecast origin (2021), so it is handled in the separate long-run multi-origin scenario and is not inserted into this 2023-origin comparison.
6. This benchmark does not establish global performance parity for ABM. A full historical benchmark across the three common origins and a strict vintage-matched evaluation remain necessary.

## Related project records

- [Current project README](../README.md)
- [Implementation status](../STATUS.md)
- [Long-run multi-origin protocol](long_run_scenario.md)
- [Russian HSE/WPP source-sensitivity analysis](russia-abm-source-sensitivity.md)
