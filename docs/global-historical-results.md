# Full-country historical fertility benchmark

**Status:** archived pre-independent-seed baseline; a rerun with independent country-origin-replicate seeds is in progress.  
**Workflow:** [global-historical-backtest, run 52604584496](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496)  
**Artifact:** [fertilityforecastlab-global-historical-backtest](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52604584496/artifacts/18182407464)  
**Code revision used by the run:** `97380a7c3caa4820701c717dc28492f7d99444ba`.  
**Current rerun:** [workflow 52615346422](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346422) on main commit `fb936c1da62bc18fefa5e77917b2a91f0d677340`, using independent deterministic country-origin-replicate streams. The tables below remain the archived results for the prior shared-seed implementation.

## Design and common cohort

The run compares three methods at forecast origins 1995, 2000 and 2006, with a 15-year horizon for each origin. It uses the ABM v0.2 forecasts generated in the workflow and recorded upstream NeuralTFR and BayesTFR forecasts. These are not new NeuralTFR or BayesTFR re-estimations.

The benchmark fails closed unless all three forecast models and all three origins are present. It then intersects observed country-origin-year cells across all models and requires that all origins remain represented in the final intersection.

| Origin | Common ISO3 areas | Common observed country-origin-year cells |
|---:|---:|---:|
| 1995 | 207 | 3,105 |
| 2000 | 186 | 2,790 |
| 2006 | 147 | 2,205 |
| **Union / total** | **210** | **8,100** |

The pooled results below therefore use 8,100 identical cells for every model, across 210 distinct ISO3 areas. The union of areas is 210; it does not mean that all 210 have observed outcomes at every origin.

Forecast availability before the observed intersection:
- ABM-reconstruction: 10,665 rows, 237 areas, 1996–2021.
- BayesTFR: 10,110 rows, 225 areas, 1996–2021.
- NeuralTFR: 8,250 rows, 214 areas, 1996–2021.

ABM generated forecasts for all 237 WPP areas. It used empirical TFR calibration in 230; seven used WPP-ASFR fallback: ESH, FLK, LKA, PSE, SDN, VAT and WLF.

## Pooled results on the common cohort

All models are evaluated on the same 8,100 cells. Each cell has equal weight in these pooled metrics.

| Model | Cells | Areas | MAE ↓ | RMSE ↓ | sMAPE ↓ | 80% coverage | 95% coverage | Winkler 80 ↓ | Winkler 95 ↓ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| NeuralTFR | 8,100 | 210 | **0.2494** | **0.3734** | **9.72%** | 81.2% | 95.6% | **1.1434** | **1.6244** |
| BayesTFR | 8,100 | 210 | 0.2847 | 0.4523 | 10.65% | 80.1% | 94.1% | 1.2739 | 1.8211 |
| ABM-reconstruction | 8,100 | 210 | 0.2849 | 0.4108 | 11.75% | 61.3% | 72.3% | 1.5945 | 3.6974 |

NeuralTFR leads in each reported pooled point and interval score. ABM's MAE is almost identical to BayesTFR's (difference about +0.00015, with lower MAE better), and ABM has lower RMSE than BayesTFR. However, ABM has higher sMAPE and distinctly worse interval scores. Its 80% and 95% intervals cover only 61.3% and 72.3% of observations, respectively. NeuralTFR and BayesTFR are much closer to nominal coverage.

## Results by forecast origin

| Origin | Model | Areas | Cells | MAE ↓ | RMSE ↓ | sMAPE ↓ | 80% coverage | 95% coverage |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1995 | NeuralTFR | 207 | 3,105 | **0.2772** | **0.4089** | **9.60%** | 84.6% | 97.3% |
| 1995 | ABM-reconstruction | 207 | 3,105 | 0.3267 | 0.4783 | 11.63% | 58.6% | 70.6% |
| 1995 | BayesTFR | 207 | 3,105 | 0.3356 | 0.5353 | 10.96% | 81.6% | 95.2% |
| 2000 | NeuralTFR | 186 | 2,790 | **0.2536** | 0.3799 | **9.92%** | 79.9% | 95.2% |
| 2000 | ABM-reconstruction | 186 | 2,790 | 0.2718 | **0.3785** | 11.88% | 62.2% | 72.5% |
| 2000 | BayesTFR | 186 | 2,790 | 0.2767 | 0.4297 | 10.48% | 79.7% | 94.4% |
| 2006 | NeuralTFR | 147 | 2,205 | **0.2051** | **0.3065** | **9.64%** | 78.3% | 93.6% |
| 2006 | BayesTFR | 147 | 2,205 | 0.2233 | 0.3380 | 10.44% | 78.5% | 92.1% |
| 2006 | ABM-reconstruction | 147 | 2,205 | 0.2426 | 0.3414 | 11.77% | 64.1% | 74.6% |

NeuralTFR has the lowest MAE and sMAPE at all three origins. The relative position of ABM and BayesTFR is less stable: ABM has a slightly lower MAE in the 1995 and 2000 cohorts, while BayesTFR has lower MAE in 2006. ABM interval under-coverage persists at every origin.

## Lead-wise ABM error and interval calibration (archived seed baseline)

The uploaded ABM forecast rows were also joined to observed TFR independently of the three-model common cohort and grouped by forecast lead. This is an ABM-only diagnostic on the pre-independent-seed run (10 replicates, shared `base_seed + replicate` stream allocation); it is not the common-cohort model comparison above. Cell counts vary slightly by lead because observed outcomes are not available for every territory/year.

| Lead | Matched cells | Areas | MAE | Bias | Mean 80% width | Mean 95% width | 80% coverage | 95% coverage |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 682 | 230 | 0.1678 | +0.0012 | 0.5377 | 0.7435 | 84.3% | 90.3% |
| 2 | 681 | 230 | 0.1963 | +0.0418 | 0.5552 | 0.7706 | 77.8% | 88.0% |
| 3 | 677 | 229 | 0.2092 | +0.0369 | 0.5805 | 0.7786 | 72.8% | 83.0% |
| 4 | 677 | 230 | 0.2410 | +0.0043 | 0.6105 | 0.8114 | 73.9% | 84.2% |
| 5 | 672 | 230 | 0.2519 | +0.0184 | 0.5791 | 0.7651 | 68.8% | 78.1% |
| 6 | 668 | 228 | 0.2808 | +0.0332 | 0.5723 | 0.7632 | 62.4% | 72.5% |
| 7 | 666 | 230 | 0.3224 | +0.0794 | 0.6089 | 0.8131 | 58.1% | 70.3% |
| 8 | 660 | 230 | 0.3317 | +0.0775 | 0.5926 | 0.7975 | 55.2% | 68.6% |
| 9 | 662 | 228 | 0.3326 | +0.0429 | 0.5730 | 0.7620 | 55.7% | 66.2% |
| 10 | 657 | 230 | 0.3670 | +0.0885 | 0.5843 | 0.7779 | 51.0% | 64.1% |
| 11 | 647 | 227 | 0.3764 | +0.1560 | 0.5395 | 0.7282 | 45.0% | 58.7% |
| 12 | 641 | 230 | 0.3931 | +0.1351 | 0.5468 | 0.7473 | 44.3% | 59.1% |
| 13 | 630 | 228 | 0.4008 | +0.1261 | 0.5479 | 0.7472 | 44.6% | 57.9% |
| 14 | 624 | 226 | 0.4121 | +0.1432 | 0.5512 | 0.7357 | 43.9% | 55.1% |
| 15 | 618 | 225 | 0.4605 | +0.2060 | 0.5409 | 0.7320 | 42.7% | 52.9% |

The error grows materially with lead: MAE rises from 0.1678 at lead 1 to 0.4605 at lead 15, and mean bias becomes increasingly positive. By contrast, the mean 80% interval width is 0.5377 at lead 1 and 0.5409 at lead 15; it does not broaden in line with the growth in forecast error. Coverage falls from 84.3% to 42.7% for nominal 80% intervals and from 90.3% to 52.9% for nominal 95% intervals.

This is strong evidence that the archived ABM interval mechanism fails to represent increasing horizon uncertainty. It is not simply an extreme-quantile Monte Carlo problem: the point error and bias also grow with lead. The same lead-wise diagnostic must be regenerated from the independent-seed run before concluding whether that pattern persists under the new RNG allocation. The nested replicate-count experiment separately tests whether Monte Carlo noise in the estimated median and quantiles explains any part of the coverage problem.

## Country-paired analysis and its estimand

For paired tests, the script first averages each loss within each ISO3 area across its available common cells (origins and target years), then compares the paired country-level losses. Thus each area has equal weight in the paired analysis. The reported bootstrap intervals are percentile intervals for the mean of the country-level loss differences, using 5,000 resamples of areas.

For each metric, the Wilcoxon signed-rank p-values are Holm-adjusted across the three model-pair comparisons within that metric. The five metric families are adjusted separately: absolute error, sMAPE, median pinball loss, Winkler 80 and Winkler 95. The bootstrap confidence intervals are pointwise percentile intervals; they are not multiplicity-adjusted.

### Mean country-level absolute error differences

Differences are model A minus model B; positive values mean model A has greater error.

| Comparison | Mean country difference | 95% bootstrap CI for the mean | Holm-adjusted Wilcoxon p |
|---|---:|---:|---:|
| ABM − NeuralTFR | +0.0339 | [+0.0107; +0.0585] | 0.00048 |
| ABM − BayesTFR | −0.0169 | [−0.0544; +0.0193] | 0.01533 |
| BayesTFR − NeuralTFR | +0.0508 | [+0.0283; +0.0753] | 0.00209 |

**Important inferential distinction:** the bootstrap interval is for the arithmetic mean country-level difference, while the p-value comes from the Wilcoxon signed-rank test, which tests a rank-based location parameter under its symmetry assumptions. They are not two calculations of the same statistic. Therefore, the Wilcoxon p-value of 0.01533 for ABM versus BayesTFR must not be interpreted as evidence that the *mean* country-level MAE difference excludes zero: its bootstrap interval includes zero.

The country-level ABM-minus-BayesTFR MAE differences are also strongly left-skewed (sample skewness −1.04): their median is +0.0367, and ABM has higher country-level MAE in 133 of 210 areas (63.3%). A smaller set of large ABM advantages pulls the arithmetic mean difference to −0.0169. Thus the mean and median summaries point in opposite directions. The signed-rank result should be treated as supplementary given this asymmetry; it is not a robust estimate of the mean effect.

The pooled MAE is a different estimand: every country-origin-year cell gets equal weight, rather than first averaging within countries and giving every country equal weight. This explains why pooled MAE is essentially tied between ABM and BayesTFR (0.2849 versus 0.2847), while the equal-country paired mean difference is −0.0169. These figures are not contradictory; they answer differently weighted questions.

For both comparisons with NeuralTFR, the bootstrap intervals for country-level MAE differences are strictly positive and the Holm-adjusted signed-rank p-values are small. The global results therefore support better NeuralTFR point accuracy on this common cohort. They do not establish a clear mean-MAE advantage of ABM over BayesTFR.

## Model uncertainty and ABM limitations

The ABM run used 10 independent stochastic replicates and 32 representatives per age. Its predictive intervals reflect agent-event stochasticity conditional on fixed behavioural priors and model structure. They do not include uncertainty in behavioural parameters, data vintage, migration or model structure.

With only 10 replicates, extreme empirical quantiles such as 2.5% and 97.5% are especially unstable. This makes the ABM's reported 95% coverage and Winkler score noisy estimates, even before accounting for the omitted uncertainty sources. The poor coverage is a warning signal, not a calibrated estimate of total forecast uncertainty.

The model remains a fertility-focused reconstruction. It does not implement male/couple matching, detailed kinship networks or international migration. Its latent priors are not harmonized global microdata estimates.

## Vintage and source limitations

This is an origin-cut pseudo-real-time backtest, not a strict historical-vintage backtest. The workflow uses current revised WPP2024 and empirical fertility histories and clips observations at each origin. It does not reconstruct the exact ASFR, exposure, mortality and empirical-data releases that forecasters could have accessed in 1995, 2000 or 2006.

NeuralTFR and BayesTFR are imported as recorded upstream forecast outputs, not freshly re-trained/re-estimated in this workflow. IHME GBD 2021 is not part of this benchmark because its published forecast origin is 2021, not 1995, 2000 or 2006; it is handled in the separate long-run multi-origin scenario. The input file SHA-256 values and environment details are retained in the artifact's `reports/global-backtest/run_manifest.json`.

## Reproducibility

The successful workflow uploaded:
- `reports/global-backtest/README.md`
- `pooled_common_cohort.csv`, `scores_by_model_origin.csv`, `scores_all_available_by_model_origin.csv`
- `country_scores.csv`, `paired_comparisons.csv`, `forecast_coverage.csv`
- `run_manifest.json`
- forecast and processed input data used by the run.

See also the [project README](../README.md), [implementation status](../STATUS.md) and [evaluation protocol](evaluation_protocol.md).
