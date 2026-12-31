# FertilityForecastStack

**Status: research candidate v0.1.0.** The stack is intended to improve point forecasts by combining the three strongest complementary published/project forecast streams in the current repository. It is not declared the winner until the six-method benchmark and additional rolling-origin tests confirm a stable gain.

## Design

The initial stack uses:

- **NeuralTFR** — recurrent quantile forecasts;
- **PooledSplineQR** — pooled spline quantile-regression forecasts;
- **ABM v0.2** — age-structured stochastic forecasts.

BayesTFR remains in the external benchmark, but the preliminary constrained historical fit put its weight at the zero boundary at origins 2000, 2006 and 2023. IHME GBD 2021 has a different published information cutoff and data-use restrictions; it is therefore scored as an external reference, not used in the first public country-level ensemble.

For each historical country/origin/target row, the trainer learns non-negative weights summing to one. The objective is country-balanced MAE with a small L2 penalty toward equal weights. We fit one global set and separate sets for 1–5, 6–10 and 11–15-year leads. A band falls back to the global fit unless it contains at least 150 country-year rows and 30 countries. The thresholds and regularization are explicit parameters of fit_horizon_weights.

The ensemble applies the same weights to each available forecast quantile. This linear quantile barycenter preserves non-crossing order, but it is not an exact mixture-distribution quantile and the weights are not posterior model probabilities. The central output is a weighted median forecast.

## Leakage controls

For a forecast made at origin T, fitting rows must meet both conditions:

1. their own forecast origin is earlier than T;
2. their observed target year is strictly earlier than T.

The actual TFR panel is restricted to rows marked as observed. The WPP/empirical panel is the current revised vintage, so this is a rolling-origin pseudo-real-time validation, not a fully archived vintage-matched backtest.

At inference, weights are renormalized over whichever of the three base models produced complete quantiles for a country-year. One- or two-component fallbacks are recorded in component_count and components_used. Those rows must not be presented as evidence for a full three-model stack. The six-model accuracy comparison uses the common cohort where all five reference models and the stack are available.

## Initial reproducible results

The following exploratory results were recomputed from the checked-in full-country backtest forecasts and the WPP2024 five-model artifact available on 30 December 2026. They are candidate evidence, not proof of global superiority.

### Rolling-origin historical validation

Weights for each test origin were trained only on targets before that origin. All methods are scored on the same three-base-model country-year rows.

| Test origin | Countries | Cells | Method | MAE | RMSE |
|---:|---:|---:|---|---:|---:|
| 2000 | 189 | 2,835 | FertilityForecastStack | **0.2441** | **0.3680** |
| 2000 | 189 | 2,835 | NeuralTFR | 0.2521 | 0.3779 |
| 2000 | 189 | 2,835 | PooledSplineQR | 0.2475 | 0.3763 |
| 2000 | 189 | 2,835 | ABM | 0.2709 | 0.3765 |
| 2006 | 150 | 2,250 | FertilityForecastStack | **0.1986** | **0.2961** |
| 2006 | 150 | 2,250 | NeuralTFR | 0.2028 | 0.3038 |
| 2006 | 150 | 2,250 | PooledSplineQR | 0.2038 | 0.3070 |
| 2006 | 150 | 2,250 | ABM | 0.2414 | 0.3379 |

Five-thousand-replicate paired bootstrap resampling uses whole ISO3 countries as clusters. At origin 2006, the stack's country-macro MAE difference versus PooledSplineQR is −0.0052 TFR (95% interval −0.0097 to −0.0006). Versus NeuralTFR it is −0.0042 (−0.0092 to +0.0006), so the interval includes zero. At origin 2000, the stack is better than NeuralTFR in the same clustered comparison, but its difference versus PooledSplineQR is not conclusive. This is encouraging but remains only two rolling test origins.

### Strict country-held-out validation

A deterministic 20% ISO3 holdout excludes 43 of the 214 countries from weight fitting; weights are fitted on the other 171 countries. Forecast scoring uses only the exact common country-year cohort across the stack and all three component methods. The same held-out split is evaluated at origins 2000 and 2006.

| Test origin | Held-out countries | Cells | Method | MAE | RMSE |
|---:|---:|---:|---|---:|---:|
| 2000 | 36 | 540 | FertilityForecastStack | 0.1820 | 0.2615 |
| 2000 | 36 | 540 | NeuralTFR | 0.1864 | 0.2683 |
| 2000 | 36 | 540 | PooledSplineQR | **0.1793** | **0.2587** |
| 2000 | 36 | 540 | ABM | 0.2111 | 0.2882 |
| 2006 | 29 | 435 | FertilityForecastStack | **0.1694** | **0.2465** |
| 2006 | 29 | 435 | NeuralTFR | 0.1734 | 0.2563 |
| 2006 | 29 | 435 | PooledSplineQR | 0.1737 | 0.2531 |
| 2006 | 29 | 435 | ABM | 0.2025 | 0.2749 |

Five-thousand-replicate paired country-cluster bootstrap intervals for the stack-minus-baseline country-macro MAE differences are:

| Origin | Baseline | Difference | 95% CI |
|---:|---|---:|---:|
| 2000 | NeuralTFR | −0.0045 | [−0.0117; +0.0025] |
| 2000 | PooledSplineQR | +0.0027 | [−0.0067; +0.0125] |
| 2006 | NeuralTFR | −0.0041 | [−0.0149; +0.0066] |
| 2006 | PooledSplineQR | −0.0043 | [−0.0121; +0.0036] |

None of these intervals establishes a significant country-held-out advantage over NeuralTFR or PooledSplineQR. At origin 2006 the stack is better than ABM, but that is not enough to claim it is the best model. Full country lists, scores and bootstrap results are written to the six-method workflow artifact.

### Comparison with the project's FertilityFusionNet

The checked-in FertilityFusionNet temporal-test forecasts also contain origin-2006 predictions. On the exact cohort shared by the stack, NeuralTFR, PooledSplineQR, ABM and FFN (123 countries, 1,845 country-year cells), the point scores are:

| Method | MAE | RMSE |
|---|---:|---:|
| FertilityForecastStack | **0.1933** | **0.2856** |
| NeuralTFR | 0.1968 | 0.2934 |
| PooledSplineQR | 0.1970 | 0.2965 |
| FertilityFusionNet | 0.2318 | 0.3230 |
| ABM | 0.2397 | 0.3321 |

A paired whole-country bootstrap puts the stack-minus-FFN country-macro MAE difference at −0.0385 (95% interval −0.0635 to −0.0150). The intervals versus NeuralTFR (−0.0091 to +0.0018) and PooledSplineQR (−0.0088 to +0.0016) include zero. FFN uses its own training split ending in 1990, so this is a shared-outcome comparison, not a fully identical training-origin experiment. Still, on this available common historical cohort, FFN does not improve the point forecast over the stack or its leading external baselines.

### Modern 2024 check (non-IHME cohort)

On the 69-country cohort shared by ABM, NeuralTFR, PooledSplineQR and BayesTFR (IHME is not included in this particular diagnostic), the stack produced MAE 0.0981 and RMSE 0.1787. NeuralTFR produced 0.0986 / 0.1843; PooledSplineQR 0.1020 / 0.1788; ABM 0.1068 / 0.1770. The stack's point-error advantage over NeuralTFR is tiny and not established by the country bootstrap; the paired 95% interval for the country-macro MAE difference is −0.0065 to +0.0052. Its 95% Winkler score is 0.927, compared with 1.023 for NeuralTFR and 0.932 for PooledSplineQR.

This 69-country diagnostic is not the final six-method cohort. The WPP2024 workflow now includes the stack in the six-method common-cohort report; IHME country-level rows remain private to the workflow under the source terms.

### Origin-2023 coefficients

The reference fit uses 8,250 common historical country-origin-year rows over 214 territories, with the latest observed training target in 2021. Its horizon weights are:

| Lead | NeuralTFR | PooledSplineQR | ABM |
|---|---:|---:|---:|
| 1–5 years | 0.424 | 0.465 | 0.111 |
| 6–10 years | 0.395 | 0.327 | 0.278 |
| 11–15 years | 0.286 | 0.353 | 0.361 |

A reference origin-2023 weight snapshot is committed at [models/fertility-forecast-stack/weights_origin_2023.json](../models/fertility-forecast-stack/weights_origin_2023.json). These coefficients are re-estimated from the historical inputs when the benchmark runs. The JSON manifest records training rows, countries, target cutoff, weights and fallback counts.

## Reproduction

The WPP2024 workflow performs these steps:

1. Import pinned historical NeuralTFR and PooledSplineQR test forecasts.
2. Run ABM v0.2 at origins 1995, 2000 and 2006.
3. Fit the stack using only observed targets earlier than origin 2023.
4. Generate the origin-2023 ABM path through 2038 and blend all available component forecasts.
5. Score ABM, NeuralTFR, PooledSplineQR, WPP2024 BayesTFR, IHME GBD 2021 and FertilityForecastStack on a common observed country-year cohort.

The workflow artifact includes ensemble_weights.json, ensemble_coverage.json, ensemble_historical_validation.csv, ensemble_country_bootstrap.csv and the forecast rows with component provenance.

## Known limitations and acceptance rule

- Only two independent historical test origins currently have out-of-time stack comparisons; both temporal and country-held-out tests have limited power.
- Historical source vintages are revised data clipped by year; they are not immutable 2000/2006 data releases.
- ABM stochastic quantiles remain sensitive to replicate count; the current origin-2023 workflow uses 50 replicates.
- The 2024 sample is one-year-ahead and relatively small. It does not establish long-horizon performance.
- Weighted quantile curves do not automatically guarantee calibrated prediction intervals. Coverage, pinball loss and Winkler scores must be checked separately.
- A single-model fallback is a routed base forecast, not an ensemble gain.
- The current 20% country-held-out test does not establish a statistically significant improvement over NeuralTFR or PooledSplineQR; repeated holdout splits and additional origins are still needed.

Do not declare the stack the best fertility model from these pilot results. Retain it as the candidate only if the six-method common-cohort benchmark, additional rolling origins, country-held-out checks and country-cluster uncertainty analysis show a stable improvement over NeuralTFR and PooledSplineQR.
