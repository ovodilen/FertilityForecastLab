# Evaluation protocol

## A. Primary historical test: same 15-year window

Run forecast origins `1995`, `2000`, `2006`, each with horizon `15`. These are the historical origins used by the NeuralTFR paper/repository. This historical comparison covers ABM, NeuralTFR, the authors’ pooled spline quantile regression (PooledSplineQR) and BayesTFR. The spline forecasts are imported from the pinned NeuralTFR repository; they are not refitted by FertilityForecastLab. IHME GBD 2021 is not used at these earlier origins because its published data include information through 2021.

For every origin:

1. Cut all model input data at the origin. No later fertility observations, later revisions, future WPP mortality, or future WPP age-specific rates may enter fitting or calibration.
2. Produce annual predictive distributions for years `origin+1` through `origin+15`.
3. Build the **common evaluation cohort** from country-years with reported TFR outcomes and valid forecasts from all four methods.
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

## C. Long-run scenarios to 2100

Show each published/modelled horizon with its actual forecast origin:

- BayesTFR posterior median and 80%/95% intervals from origin 2023 to 2100;
- ABM median and 80%/95% simulation intervals from origin 2023 to 2100, with its mortality, migration and latent-prior assumptions;
- published NeuralTFR and PooledSplineQR direct forecasts from origin 2023 only to 2038 (15 years); the spline regression is a pooled quantile model with coefficients shared across countries;
- IHME GBD 2021 Reference forecast from origin 2021 to 2100, with its published 95% uncertainty intervals.

The five-way comparison is calendar-year aligned for 2024–2038 and must use the exact intersection of country/territory coverage for all five methods. It is **not** a same-origin comparison: IHME GBD has a two-year-earlier information cutoff. Record this caveat alongside all summary results. From 2039 to 2100 compare only ABM, BayesTFR and IHME GBD because neither NeuralTFR nor PooledSplineQR has a published direct forecast beyond 2038.

Do not present a single 2100 ranking as if all methods were validated over equal horizons. Report the five-way common-horizon scenario comparison separately from the three-method post-2038 scenario comparison. Do not construct recursive NeuralTFR or PooledSplineQR values after 2038 and treat them as published forecasts.

The GBD 2021 historical estimates through 2021 must not be inserted into the 1995/2000/2006 historical backtests. Those are retrospective GBD estimates built with data through 2021, not forecasts that could have been issued at those earlier origins.

## D. Data-vintage and leakage checks

- Assert `max(training_year) <= origin` for each backtest.
- Keep an `is_observed` field and score only true observations.
- Exclude national projections/model outputs from the empirical training panel unless the method explicitly uses them as projections; label those separately.
- Preserve the original source for every empirical fertility observation.
- For ABM, `qx` is selected at the origin and held constant in historical backtests. Future WPP life-table rows are not used in that backtest.
- Hash all downloaded inputs and record the UN manifest retrieval date.
