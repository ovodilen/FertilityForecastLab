# Implementation status — 0.1.0

## Implemented and checked

- Weighted female-agent fertility microsimulation reconstructed from the high-level design in Makarov et al. (2023).
- Optimized cohort-fertility lookup and vectorized peer-effect calculation. The optimization was checked against the prior run: the 225 ABM forecasts were numerically identical (maximum absolute difference 0).
- WPP2024 downloader driven by the official UN catalogue; streams selected columns in chunks and records the catalogue and input SHA-256 hashes.
- WPP single-age female ASFR, female exposure and female mortality panel builder.
- Togo's 19 January 2026 WPP interim exposure update applied by UN location ID, year and single age. Fertility and mortality rates remain unchanged according to the official UN release note.
- Empirical TFR source preservation, projection-row exclusion where flagged, annual-median harmonization, and raw retention of unmatched locations.
- WPP age schedules harmonized to the observed empirical TFR through each forecast origin; future TFR values are excluded from historical calibration.
- Historical ABM mode holds mortality at the origin schedule; an explicit WPP-medium future-mortality scenario is available for long-run projections.
- NeuralTFR and BayesTFR recorded forecast importers, common-cohort scoring, and country-paired bootstrap/Holm comparisons.
- **19 Python tests pass in GitHub Actions** on the optimized ABM commit. The common-cohort evaluation update adds one more test; its latest CI run has passed as well.

## First complete real-data pilot

The first WPP2024 pilot completed successfully:

https://github.com/ovodilen/FertilityForecastLab/actions/runs/52396905246

The workflow produced a WPP panel of 3,614,487 rows, with 237 mapped ISO3 territories, years 1950–2100 and ages 0–100. The observed empirical-TFR panel contains 15,907 country-years for 230 ISO3 areas. The ABM ran on CHN, IND, NGA, RUS and USA at origins 1995, 2000 and 2006, with a 15-year horizon.

The same ABM output was reproduced after optimization with maximum numerical difference 0. The artifact and run manifest are available from the workflow page.

### Results on the common sample

All methods were scored on 225 identical country-origin-year cells:

| Model | MAE | RMSE | sMAPE |
|---|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% |
| ABM reconstruction | 0.2707 | 0.3506 | 13.31% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% |

NeuralTFR has the lowest point errors in this pilot. ABM is close to BayesTFR on pooled MAE but worse by sMAPE and has very poor interval coverage. The paired test uses only five country clusters, so the results are exploratory.

See [the full pilot report](reports/pilot/first-five-country-results.md) and [common-cohort tables](reports/pilot/).

## Current real-data experiment

A refreshed data-pilot run is in progress to publish the corrected report with both common-cohort metrics and separate full-coverage descriptive metrics. The latest workflow is:

https://github.com/ovodilen/FertilityForecastLab/actions/workflows/data-pilot.yml

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country pilot is too small for strong inferential conclusions.
- Full-world backtests and 2100 scenario comparisons have not yet been completed.
- The ABM's education, income, housing and reproductive-behaviour attributes still use explicit latent priors; they are not estimated from a harmonized global microdata panel.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented in v0.1.
- ABM interval uncertainty omits behavioural-parameter, data-vintage, migration and model-structure uncertainty; current interval coverage is far below nominal.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by completed, leakage-controlled historical backtests and independent behavioural calibration.
