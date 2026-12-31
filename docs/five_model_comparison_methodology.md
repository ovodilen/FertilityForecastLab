# Methodological comparison: five reference methods and a derived ensemble

This document defines how the five external reference methods and the optional derived
FertilityForecastStack are compared in FertilityForecastLab. It separates forecast accuracy,
uncertainty calibration and long-run scenario divergence. A single leaderboard across every
origin and horizon would be statistically misleading.

## Model passports

| Method | Forecast mechanism | Inputs and temporal horizon | Central functional | Uncertainty represented |
|---|---|---|---|---|
| ABM v0.2 | Compressed person-state, age-structured stochastic fertility microsimulation | WPP2024 single-age population stocks, ASFR and mortality-adjusted person-year exposure; observed empirical TFR calibration; direct forecasts from specified origin, up to 2100 | Median across stochastic simulation replicates | Legacy reports: variation across weighted-representative events conditional on fixed priors; R0-03 candidate: binomial events over compressed person counts, pending matched validation |
| NeuralTFR | GRU encoder–decoder recurrent neural model | 12-year country histories; direct 15-year forecast; pinned multi-country empirical TFR panel | 50th predictive quantile; refreshed version uses component-wise median across 10 trained seeds | Predictive quantile spread; seed aggregation adds model-training variability but is not a Bayesian posterior |
| PooledSplineQR | Pooled quantile regression with a linear-spline basis and coefficients shared across countries | End-of-history TFR level plus the three most recent annual changes; direct 15-year forecast | 50th predictive quantile | Quantile spread from the fitted pooled predictive model; no separate Bayesian posterior |
| BayesTFR | Bayesian hierarchical fertility-transition model with Phase II and Phase III | Annual or five-year TFR histories; posterior forecasts depend on input vintage and MCMC configuration | Must be identified by release: the published WPP2024 projection uses a mean trajectory; historical upstream summaries may carry an explicit median; the custom 2023–2100 run reports posterior summaries | Posterior predictive uncertainty, conditional on model, prior, data and MCMC convergence |
| IHME GBD 2021 | Global Burden of Disease fertility model, published Reference scenario | Source origin 2021; forecasts for 2022–2100; 204 source countries/territories | Source val field; it is not relabelled as a posterior median | Published 95% uncertainty bounds only; the adapter does not invent an 80% interval |
| FertilityForecastStack | Derived, non-negative horizon-banded quantile barycenter of NeuralTFR, PooledSplineQR and ABM | Forecast origin supplied at run time; up to 15 years; country-balanced MAE weights fitted only on outcomes strictly before origin | Weighted 50th quantile of available component forecasts | Quantile spread of the weighted component quantile curves; this is not an exact mixture posterior |

### ABM v0.2

The ABM initializes its single-age stocks from WPP female population counts, not person-year exposure. It estimates simulated annual person-years over each annual transition from the WPP reference-date stock and age-specific `qx` using a `1 - qx/2` approximation (uniform deaths within the year, no migration). WPP's published person-year exposure remains a distinct source measure and must not be substituted for the population stock. The R0-03 development candidate represents women as compressed latent-state groups with exact integer person counts and unit weights; birth and survival events are drawn over those person counts. `agents_per_age` controls latent-state prototype resolution, not event-trial count. Previously published historical/modern scores were produced by the pre-R0-03 weighted-representative event mechanism and remain audit baselines until the candidate is validated on matched historical and modern cohorts.

Observed empirical TFR is used to calibrate country fertility schedules when a valid
history is available; seven WPP areas fall back to WPP age-specific fertility schedules
in the all-area runs. The modern benchmark records the calibration source per ABM
country-year and reports how many fallback cells/countries enter the five-model common
cohort; a fallback must never be described as empirically calibrated. The current model still uses explicit latent priors for some
education, income, housing and reproductive-behaviour attributes. It does not yet
represent the complete partner-formation, kinship, migration and socio-economic
transition system described in the agent-based digital-twin paper.

Consequently, ABM intervals quantify stochastic simulation variation, not total
forecast uncertainty. They omit uncertainty in behavioural parameters, priors,
source vintages, migration and model structure.

### NeuralTFR

NeuralTFR is a recurrent GRU encoder–decoder trained on 12-year histories to predict
the next 15 years. It produces 2.5%, 10%, 50%, 90% and 97.5% quantiles. FertilityForecastLab
uses the recorded origin-2023 historical and modern forecasts from the pinned upstream
repository. A separate refresh trains ten seeds from scratch on a data panel truncated
at 2025 and reports forecasts for 2026–2040.

A component-wise median across trained seeds is an ensemble summary. It should not be
described as posterior inference or as a guarantee of calibrated uncertainty.

### PooledSplineQR

PooledSplineQR is the interpretable statistical baseline from the NeuralTFR paper. It
uses the TFR level at the end of the historical input and the three most recent annual
changes. Each predictor is expanded with linear-spline hinges at nine training deciles.
Coefficients are shared across countries; a second-difference penalty of 0.1 smooths
coefficients across forecast years. The reference implementation uses full-batch Adam
for 4,000 steps, learning rate 0.05, two PyTorch threads and five non-crossing quantiles.

The historical and origin-2023 modern forecasts are imported from the authors' recorded
outputs at the same pinned revision as NeuralTFR. The origin-2025 refresh fits the same
reference implementation on the exact refreshed panel used by NeuralTFR-2025. It is not
extrapolated beyond its direct 15-year horizon.

### BayesTFR: two distinct experimental uses

1. **Published WPP2024 BayesTFR vintage:** the modern comparison uses the published
   projection from origin 2023. Its central summary is the mean trajectory. It is scored
   against observed TFR but is not re-estimated by the modern workflow.
2. **Custom BayesTFR MCMC to 2100:** the long-run scenario uses a separately prepared
   empirical panel through 2023 and a fresh two-phase posterior calculation. Phase II
   and Phase III iteration counts, thinning, burn-in, seeds and chain checkpoints are
   recorded in the run manifest. It is a different fit from the published WPP2024
   projection. Posterior summaries are not considered scientifically usable until
   chain diagnostics establish convergence.

Historical origin-specific BayesTFR records imported from the pinned NeuralTFR source
are a third recorded forecast vintage; they are used only for the historical backtest.

### IHME GBD 2021

The adapter selects only the GBD 2021 Total Fertility Rate, Rate metric and Reference
scenario. Its forecast information cutoff is 2021, two years earlier than the 2023
origin used by ABM, NeuralTFR, PooledSplineQR and BayesTFR in the modern/long-run
comparisons. It provides lower and upper 95% bounds; q10 and q90 remain missing.

IHME country-year values and country-level scores are kept in the ephemeral workflow
only. Public artifacts expose aggregate model scores and paired aggregate comparisons,
not country-specific GBD values or country-level GBD availability.

## Comparison matrix: which models can be compared?

| Experiment | Methods | Targets / horizon | Valid interpretation |
|---|---|---|---|
| Historical pseudo-real-time backtest | ABM, NeuralTFR, PooledSplineQR, BayesTFR | Origins 1995, 2000, 2006; 15 leads per origin; observed outcomes on exact four-model common cells | Retrospective error, interval score and quantile calibration; source data are current revisions cut at each origin, not fully frozen historical vintages |
| Modern observed-outcome benchmark | ABM, NeuralTFR, PooledSplineQR, WPP2024 BayesTFR, IHME GBD 2021, FertilityForecastStack | Observed 2024 (primary), 2024–2025 (extended; 2025 sparse); direct paths available through 2038 | Realized short-horizon error on the exact six-method common country-year cohort; calendar-year aligned but information cutoffs differ |
| Long-run scenario | ABM, NeuralTFR, PooledSplineQR, custom BayesTFR, IHME GBD 2021 | 2024–2038 five-way; 2039–2100 ABM/BayesTFR/IHME only | Scenario divergence, uncertainty width and sensitivity—not 2100 forecast accuracy |
| Same-origin refresh | NeuralTFR-2025, PooledSplineQR-2025 | Same training panel truncated at 2025; direct 2026–2040 forecast | Difference between two forecast paths and interval widths on their common country-years; not an accuracy ranking because future observed TFR is unavailable |

## Metrics and their estimands

### Point accuracy

- **MAE** gives the average absolute TFR error and is relatively interpretable in births
  per woman.
- **RMSE** penalizes large misses more strongly.
- **sMAPE** expresses a symmetric relative error; it can behave differently from MAE
  when TFR levels are low.
- **Bias** is forecast central value minus observed TFR. Positive values indicate
  systematic overprediction.

Equal country-year weighting gives each matched country-year equal influence.
Female-exposure-weighted MAE gives greater influence to country-years with more women
aged 15–49. These answer different questions and must be shown side by side.

### Probabilistic accuracy and calibration

For methods that publish the relevant quantile, pinball loss is calculated at 2.5%,
10%, 50%, 90% and 97.5%. Lower loss is better. The empirical fraction of observations
below a nominal q-quantile should be close to q. Coverage of the central 80% and 95%
intervals should be compared with nominal 80% and 95%, but coverage alone rewards
arbitrarily wide intervals; therefore interval widths and Winkler scores are reported.

The scoring functional matters:

- ABM, NeuralTFR and PooledSplineQR provide median/quantile central forecasts; median
  pinball and median calibration are meaningful for them.
- FertilityForecastStack is a weighted quantile barycenter of those three methods, so its
  central value is a median-like weighted quantile and its intervals are assessed empirically.
- The published WPP2024 BayesTFR central estimate is a mean trajectory.
- IHME val is a source central estimate, not a documented posterior median.

Accordingly, median pinball loss and empirical 50% quantile calibration are n/a for
WPP2024 BayesTFR and IHME GBD 2021. MAE, RMSE, sMAPE and bias remain valid for all
central estimates. IHME's 80% coverage and 80% interval score are also n/a: a 95%
interval must not be mechanically rescaled or treated as an 80% interval.

### Inference

Country-cluster bootstrap resampling treats countries, not individual country-years,
as independent units. Wilcoxon signed-rank tests examine paired country-level score
differences; Holm correction controls family-wise error within the defined comparison
family. Effect sizes and confidence intervals matter more than a binary winner label.
Small cohorts (especially 2025) yield unstable intervals and low power.

## Interpretation rules

1. The modern reference comparison is not a same-origin tournament: IHME has origin
   2021 and other methods, including the stack, use origin 2023. The stack is scored only
   when all five reference methods also have a valid observed country-year.
2. Historical backtests use modern revised histories clipped at forecast origin. They
   are pseudo-real-time, not exact vintage-matched backtests.
3. Common-cohort scores apply only to country-year cells with an observed outcome and
   valid forecasts from every included model; countries excluded by any model are not
   represented in that score.
4. The 2025 observed cohort is sparse and descriptive; do not make global winner claims
   from nine or fewer countries.
5. The 2100 comparison is a scenario comparison, not a validated accuracy contest.
   NeuralTFR and PooledSplineQR are not extended beyond their published direct horizon.
6. No model is declared best from one metric. A defensible synthesis considers point
   error, quantile calibration, interval sharpness, exposure weighting, country coverage,
   forecast horizon, source vintage and uncertainty construction together.

## Pinned sources

- NeuralTFR implementation, recorded forecasts and pooled spline reference implementation:
  https://github.com/FaMori/NeuralTFR/tree/376fb7611a368f9e79d739a36612981cc35e77d7
- Article: Ciganda et al. (2026), NeuralTFR and pooled quantile-regression baselines:
  https://arxiv.org/abs/2605.23858
- WPP2024 BayesTFR source: PPgp/wpp2024@2da7768ae64fc74105d3f9e98f9a74d37b62f99a
- IHME GBD 2021 study: https://doi.org/10.1016/S0140-6736(24)00550-6


## Derived ensemble: FertilityForecastStack

FertilityForecastStack is documented separately in [the stack specification](fertility_forecast_stack.md).
It uses NeuralTFR, PooledSplineQR and ABM; BayesTFR received approximately zero weight in
preliminary non-negative historical fits, while IHME GBD 2021 is not mixed into pre-2021
training because its published origin differs and its country-level values are restricted.
Weights are fitted on country-balanced MAE with simplex constraints, mild shrinkage toward
equal weights, and separate lead bands 1–5, 6–10 and 11–15. Sparse lead bands use global
weights. Every training outcome year must be strictly earlier than the deployment origin.

At forecast time, the weights are renormalized over available component forecasts. The
output records component_count and components_used, so a one-model or two-model fallback
is distinguishable from a full stack. The current evidence is promising but limited to two
rolling historical test origins and a one-year modern diagnostic; it does not yet establish
universal superiority over NeuralTFR or PooledSplineQR.
