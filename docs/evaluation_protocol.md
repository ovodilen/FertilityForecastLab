# Evaluation protocol

## A. Primary historical test: same 15-year window

Run forecast origins `1995`, `2000`, `2006`, each with horizon `15`. These are the historical origins used by the NeuralTFR paper/repository.

For every origin:

1. Cut all model input data at the origin. No later fertility observations, later revisions, future WPP mortality, or future WPP age-specific rates may enter fitting or calibration.
2. Produce annual predictive distributions for years `origin+1` through `origin+15`.
3. Build the **common evaluation cohort** from country-years with reported TFR outcomes and valid forecasts from all three methods.
4. Retain the same ISO3 countries and target years for each paired model comparison.
5. Score only reported outcomes. Never score linearly interpolated gaps as if they were observations.

### Required scores

- MAE, RMSE and sMAPE for the median forecast.
- Pinball loss at 0.10, 0.50 and 0.90 (and ideally all five NeuralTFR quantiles).
- Empirical coverage of the nominal 80% and 95% intervals.
- Winkler interval score at 80% and 95%.

Report results separately by origin, fertility level (e.g. TFR <1.5, 1.5–2.1, >2.1), region and source quality. Report both country-weighted and population-weighted summaries; do not silently treat the two as interchangeable.

## B. Statistical comparison

Use country-paired differences in model loss. Bootstrap countries (not individual country-years) to preserve within-country dependence. Report 95% bootstrap intervals and adjust the family of pairwise tests with Holm's method. A lower mean error alone is not evidence that the difference is statistically distinguishable. Publish the exact sample size and countries contributing to each paired test.

## C. 2100 long-run scenarios

Use a common long-run origin (initially 2023) and show:

- BayesTFR posterior median and 80%/95% intervals to 2100;
- ABM median and 80%/95% simulation intervals to 2100, with its mortality, migration and latent-prior assumptions;
- published NeuralTFR direct forecast only to 2038 (15 years after 2023).

Optionally show a chained NeuralTFR trajectory after 2038, but label it **recursive extrapolation, outside the published/trained horizon** and do not include it in the formal model ranking. A separately retrained NeuralTFR variant with a longer training target is another model and needs its own evaluation.

Do not present a single 2100 ranking as if all three models were validated over equal horizons. Report the 15-year ranking separately from the long-run scenario comparison.

## D. Data-vintage and leakage checks

- Assert `max(training_year) <= origin` for each backtest.
- Keep an `is_observed` field and score only true observations.
- Exclude national projections/model outputs from the empirical training panel unless the method explicitly uses them as projections; label those separately.
- Preserve the original source for every empirical fertility observation.
- For ABM, `qx` is selected at the origin and held constant in historical backtests. Future WPP life-table rows are not used in that backtest.
- Hash all downloaded inputs and record the UN manifest retrieval date.
