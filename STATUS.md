# Implementation status — 0.1.0

## Implemented and checked

- Weighted female-agent fertility microsimulation reconstructed from the high-level design in Makarov et al. (2023).
- WPP2024 downloader driven by the official UN catalogue; streams selected columns in chunks and records the catalogue and input SHA-256 hashes.
- WPP single-age female ASFR, female exposure and female mortality panel builder.
- Togo's 19 January 2026 WPP interim exposure update applied by UN location ID, year and single age. Fertility and mortality rates remain unchanged according to the official UN release note.
- Empirical TFR source preservation, projection-row exclusion where flagged, annual-median harmonization, and raw retention of unmatched locations.
- WPP age schedules harmonized to the observed empirical TFR through each forecast origin; future TFR values are excluded from historical calibration.
- Historical ABM mode holds mortality at the origin schedule; an explicit WPP-medium future-mortality scenario is available for long-run projections.
- NeuralTFR and BayesTFR recorded forecast importers, common scoring and country-paired bootstrap/Holm comparisons.
- **19 Python tests pass locally; latest GitHub Actions tests workflow is green.**

## Current real-data experiment

The data-pilot workflow is running on GitHub Actions. It downloads the official WPP data and pinned NeuralTFR inputs, then attempts the WPP panel build and the five-country historical comparison (RUS, CHN, USA, IND, NGA; origins 1995/2000/2006; 15-year horizon). The run is available at:

https://github.com/ovodilen/FertilityForecastLab/actions/runs/52396905246

The experiment uses NeuralTFR's and BayesTFR's **recorded upstream forecasts**, not fresh retraining or MCMC execution in this workflow. The ABM is run locally within this workflow with 10 stochastic replicates and 32 weighted agents per age. The resulting data/report artifact is published only if all steps finish successfully.

## Not yet established

- No result yet proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The five-country pilot is too small for strong inferential conclusions, even with country-paired intervals and multiple-test adjustment.
- Full-world backtests and 2100 scenario comparisons have not yet been completed.
- The ABM's education, income, housing and reproductive-behaviour attributes still use explicit latent priors; they are not estimated from a harmonized global microdata panel.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented in v0.1.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by completed, leakage-controlled historical backtests and independent behavioural calibration.
