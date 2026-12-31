> **ABM implementation note (2027-01-01):** this report's ABM scores predate the R0-02 population-stock/exposure correction and are an archived audit baseline, not validation of the corrected model.

# Four-model historical backtest: completed results

**Primary run:** [global-historical-backtest #52711393275](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52711393275), successful.
**Detailed run:** [global-historical-detailed-analysis #52717369269](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52717369269), successful.
**Primary artifact:** fertilityforecastlab-global-historical-backtest, ID 18226727796.
**Detailed artifact:** fertilityforecastlab-global-historical-detailed-52711393275, ID 18226083579.

This report compares ABM v0.2, NeuralTFR, PooledSplineQR and BayesTFR at historical origins 1995, 2000 and 2006, with a 15-year horizon. It is separate from the five-model modern-vintage benchmark and from the custom BayesTFR scenario to 2100.

## Cohort

The strict four-model intersection contains **210 ISO3 areas and 8,100 country-origin-year cells**. By origin it contains 207 areas / 3,105 cells (1995), 186 / 2,790 (2000), and 147 / 2,205 (2006). Every model is scored on these same cells. This is an origin-cut pseudo-real-time backtest using current revised historical sources clipped at each origin, not a fully archived reconstruction of the data vintages available in those years.

## Pooled results

| Model | MAE ↓ | RMSE ↓ | sMAPE ↓ | Bias | Coverage 80% | Coverage 95% | Winkler 80 ↓ | Winkler 95 ↓ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ABM v0.2 | 0.2858 | 0.4098 | 11.81% | +0.0629 | 60.2% | 71.4% | 1.6028 | 3.7734 |
| NeuralTFR | 0.2494 | 0.3734 | 9.72% | −0.0937 | 81.2% | 95.6% | **1.1434** | **1.6244** |
| PooledSplineQR | **0.2454** | **0.3697** | **9.56%** | −0.0801 | 81.2% | 96.0% | 1.1695 | 1.6890 |
| BayesTFR | 0.2847 | 0.4523 | 10.65% | −0.0740 | 80.1% | 94.1% | 1.2739 | 1.8211 |

Errors are in children per woman. Lower MAE, RMSE, sMAPE and Winkler scores are better. Coverage should be close to the nominal 80% and 95%.

**Main finding:** PooledSplineQR and NeuralTFR are practically tied on point accuracy; their MAE difference is about 0.0040 TFR and is not statistically significant after Holm correction. NeuralTFR has the best 95% interval score. The 80% interval-score difference does not pass the 5% Holm threshold. BayesTFR has worse point errors here but relatively strong unconditional quantile calibration. ABM has MAE close to BayesTFR but materially undercovers.

## Female-exposure-weighted scores

Each country-origin-year is weighted by WPP2024 female exposure/person-years summed over ages 15–49 in the target year. All 35 single-age groups must be present and positive. The weights affect evaluation only and are not model inputs.

| Model | Weighted MAE ↓ | Weighted RMSE ↓ | Weighted sMAPE | Coverage 80% | Coverage 95% | Weighted Winkler 95 ↓ |
|---|---:|---:|---:|---:|---:|---:|
| ABM v0.2 | 0.2568 | 0.3421 | 12.48% | 57.8% | 69.0% | 3.1781 |
| NeuralTFR | 0.1723 | 0.2625 | 7.38% | 90.3% | 98.2% | **1.2847** |
| PooledSplineQR | **0.1672** | **0.2573** | 7.22% | 89.4% | 98.3% | 1.3485 |
| BayesTFR | 0.2018 | 0.3434 | 8.09% | 90.8% | 98.2% | 1.3730 |

Exposure weighting changes the estimand because large populations contribute more. It does not replace equal-country-year metrics; both should be retained.

## Results by origin

| Origin | Model | Countries | MAE ↓ | RMSE ↓ | sMAPE ↓ | Coverage 80% | Coverage 95% | Winkler 95 ↓ |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1995 | PooledSplineQR | 207 | **0.2704** | 0.3999 | **9.40%** | 85.0% | 97.4% | 1.8352 |
| 1995 | NeuralTFR | 207 | 0.2772 | 0.4089 | 9.60% | 84.6% | 97.3% | **1.7401** |
| 1995 | BayesTFR | 207 | 0.3356 | 0.5353 | 10.96% | 81.6% | 95.2% | 1.9984 |
| 1995 | ABM v0.2 | 207 | 0.3288 | 0.4782 | 11.70% | 57.8% | 69.4% | 4.6537 |
| 2000 | PooledSplineQR | 186 | **0.2491** | 0.3785 | **9.65%** | 80.1% | 96.2% | 1.6600 |
| 2000 | NeuralTFR | 186 | 0.2536 | 0.3799 | 9.92% | 79.9% | 95.2% | **1.6282** |
| 2000 | BayesTFR | 186 | 0.2767 | 0.4297 | 10.48% | 79.8% | 94.4% | 1.7652 |
| 2000 | ABM v0.2 | 186 | 0.2710 | **0.3762** | 11.84% | 61.6% | 71.5% | 3.4810 |
| 2006 | NeuralTFR | 147 | **0.2051** | **0.3065** | **9.64%** | 78.3% | 93.6% | **1.4567** |
| 2006 | PooledSplineQR | 147 | 0.2058 | 0.3095 | 9.67% | 77.3% | 93.6% | 1.5197 |
| 2006 | BayesTFR | 147 | 0.2233 | 0.3380 | 10.44% | **78.6%** | 92.1% | 1.6423 |
| 2006 | ABM v0.2 | 147 | 0.2438 | 0.3406 | 11.92% | 61.9% | 74.0% | 2.9037 |

Spline is marginally better on point error at origins 1995 and 2000; NeuralTFR is marginally better at 2006. This is consistent with the overall result that the two methods are close.

## Error by forecast lead

Selected leads are shown; the detailed artifact contains all 15 leads.

| Lead | Model | Country-years | MAE ↓ | Coverage 80% | Coverage 95% | Winkler 95 ↓ |
|---:|---|---:|---:|---:|---:|---:|
| 1 | PooledSplineQR | 540 | **0.1083** | 87.8% | 98.7% | 0.9448 |
| 1 | NeuralTFR | 540 | 0.1092 | 79.6% | 94.6% | **0.8456** |
| 1 | BayesTFR | 540 | 0.1144 | 85.4% | 93.3% | 0.9622 |
| 1 | ABM v0.2 | 540 | 0.1435 | 86.3% | 93.7% | 1.2806 |
| 5 | PooledSplineQR | 540 | **0.1913** | 80.9% | 97.0% | 1.3583 |
| 5 | NeuralTFR | 540 | 0.1929 | 84.6% | 97.0% | **1.3549** |
| 5 | BayesTFR | 540 | 0.2248 | 84.8% | 95.9% | 1.5097 |
| 5 | ABM v0.2 | 540 | 0.2327 | 69.8% | 80.0% | 2.3307 |
| 10 | PooledSplineQR | 540 | **0.2881** | 79.6% | 95.6% | 1.9300 |
| 10 | NeuralTFR | 540 | 0.2944 | 80.4% | 95.9% | **1.8887** |
| 10 | ABM v0.2 | 540 | 0.3231 | 51.1% | 65.6% | 4.2130 |
| 10 | BayesTFR | 540 | 0.3350 | 78.1% | 93.9% | 2.0394 |
| 15 | PooledSplineQR | 540 | **0.3766** | 80.9% | 95.6% | 2.3759 |
| 15 | NeuralTFR | 540 | 0.3790 | 78.5% | 93.3% | **2.2727** |
| 15 | BayesTFR | 540 | 0.4228 | 72.0% | 90.9% | 2.5778 |
| 15 | ABM v0.2 | 540 | 0.4122 | 44.3% | 55.0% | 7.1499 |

ABM interval quality deteriorates severely with lead: 80% coverage falls from 86.3% at lead 1 to 44.3% at lead 15; 95% coverage falls from 93.7% to 55.0%. The mean 80% width stays almost unchanged (0.5377 to 0.5409), despite the increasing point error. This is consistent with omitted parameter/structural uncertainty and unstable tails from only 10 simulation replicates.

## Results by observed fertility level

| Observed TFR band | Model | Country-years | MAE ↓ | Exposure-weighted MAE ↓ | Coverage 80% | Coverage 95% |
|---|---|---:|---:|---:|---:|---:|
| <1.5 | NeuralTFR | 1,480 | **0.1339** | **0.0716** | 82.1% | 91.6% |
| <1.5 | PooledSplineQR | 1,480 | 0.1450 | 0.0809 | 80.6% | 94.0% |
| <1.5 | ABM v0.2 | 1,480 | 0.1962 | 0.1681 | 62.6% | 73.0% |
| <1.5 | BayesTFR | 1,480 | 0.2049 | 0.1328 | 64.1% | 86.5% |
| 1.5–<2.1 | BayesTFR | 2,739 | **0.1390** | **0.1290** | 83.7% | 96.8% |
| 1.5–<2.1 | PooledSplineQR | 2,739 | 0.1393 | 0.1408 | 84.9% | 98.1% |
| 1.5–<2.1 | NeuralTFR | 2,739 | 0.1524 | 0.1536 | 83.4% | 97.9% |
| 1.5–<2.1 | ABM v0.2 | 2,739 | 0.2264 | 0.2841 | 62.1% | 73.6% |
| ≥2.1 | PooledSplineQR | 3,881 | **0.3587** | **0.2302** | 78.9% | 95.2% |
| ≥2.1 | ABM v0.2 | 3,881 | 0.3618 | 0.2799 | 58.0% | 69.1% |
| ≥2.1 | NeuralTFR | 3,881 | 0.3620 | 0.2364 | 79.4% | 95.5% |
| ≥2.1 | BayesTFR | 3,881 | 0.4181 | 0.2917 | 83.8% | 95.1% |

These strata are descriptive. No separate multiple-testing-adjusted inference was run within each fertility band; very small differences should not be called a reliable winner.

## Quantile calibration

Empirical share of observations at or below each predicted quantile; nominal targets are 2.5%, 10%, 50%, 90% and 97.5%.

| Model | Below Q2.5 | Below Q10 | Below Q50 | Below Q90 | Below Q97.5 |
|---|---:|---:|---:|---:|---:|
| ABM v0.2 | 17.5% | 23.9% | 55.4% | 84.1% | 88.9% |
| NeuralTFR | 1.8% | 6.0% | 39.6% | 87.2% | 97.4% |
| PooledSplineQR | 1.4% | 5.7% | 42.2% | 87.0% | 97.4% |
| BayesTFR | 3.1% | 10.7% | 50.5% | 90.9% | 97.2% |

BayesTFR's historical quantiles are closest to nominal unconditional calibration. NeuralTFR and spline underpredict lower/central quantiles, while their Q97.5 is close to nominal. ABM's lower quantiles are too high and upper quantiles too low: its intervals are materially under-dispersed.

## Paired inference and interpretation

Country-cluster bootstrap and paired Wilcoxon tests use countries as independent units; each country's score is averaged across its available common cells. Holm correction is applied within the comparison family.

| Metric | A − B | Mean difference | 95% bootstrap CI | Holm p |
|---|---|---:|---:|---:|
| MAE | NeuralTFR − PooledSplineQR | +0.00566 | [−0.00073; +0.01294] | 0.2221 |
| sMAPE | NeuralTFR − PooledSplineQR | +0.18281 pp | [−0.01366; +0.38976] | 0.2157 |
| Winkler 80 | NeuralTFR − PooledSplineQR | −0.02680 | [−0.05351; −0.00188] | 0.0758 |
| Winkler 95 | NeuralTFR − PooledSplineQR | −0.08100 | [−0.11490; −0.04520] | <0.0001 |
| MAE | BayesTFR − NeuralTFR | +0.05080 | [+0.02860; +0.07490] | 0.0031 |
| MAE | BayesTFR − PooledSplineQR | +0.05650 | [+0.03400; +0.07870] | 0.0009 |
| MAE | ABM v0.2 − NeuralTFR | +0.03486 | [+0.01130; +0.05980] | 0.0009 |
| MAE | ABM v0.2 − PooledSplineQR | +0.04050 | [+0.01610; +0.06730] | 0.0003 |

Point-error advantage of NeuralTFR over spline is not statistically established. NeuralTFR does have a significant 95% interval-score advantage. The nominal bootstrap CI for Winkler80 is slightly below zero, but Holm-adjusted Wilcoxon p=0.0758, so it is not significant at 0.05. ABM versus BayesTFR MAE ordering is not robust: pooled errors are nearly equal and the country-bootstrap CI crosses zero even though the Wilcoxon test gives p=0.0247.

## Model conclusions

- **PooledSplineQR:** best pooled point metrics by a small margin. Its accuracy is essentially tied with NeuralTFR despite a simpler, interpretable structure. Its 95% interval score is slightly worse and lower quantiles underpredict on this cohort.
- **NeuralTFR:** strongest 95% interval score and practically tied point accuracy. Its main demonstrated advantage is uncertainty sharpness/quality at 95%, not statistically superior median error.
- **BayesTFR:** weaker point error in this historical cohort, but strongest unconditional quantile calibration. This historical recorded vintage is distinct from the published WPP2024 mean-trajectory projection and from the new custom MCMC run to 2100.
- **ABM v0.2:** central MAE close to BayesTFR but much weaker interval calibration, especially at long leads. Its 10 replicates make historical tail estimates noisy; its intervals omit behavioural-parameter and structural uncertainty.

## Limitations and next experiments

- The common cohort covers 210 of 237 WPP territories; findings do not generalize automatically to excluded areas.
- The modern five-model observed benchmark for 2024–2025 is separate and still running; it has a different information cutoff for IHME (origin 2021).
- The custom BayesTFR MCMC to 2100 is still running; no long-run posterior or convergence claim is made until its chains pass diagnostics.
- The same-panel origin-2025 NeuralTFR/PooledSplineQR experiment is not yet complete; it is a forecast-path comparison, not an accuracy ranking because 2026–2040 outcomes are unavailable.
- Historical source vintages are current/revised histories clipped at forecast origin, not exact archived data vintages.

## Reproducibility

- Primary full-country run: 52711393275; artifact: 18226727796.
- Detailed post-run workflow: 52717369269; artifact: 18226083579.
- NeuralTFR/PooledSplineQR pinned upstream revision: 376fb7611a368f9e79d739a36612981cc35e77d7.
- The detailed artifact includes equal-weight, female-exposure-weighted, by-origin, by-lead, fertility-band, country-level and quantile-calibration CSVs plus SHA-256 input manifest.
