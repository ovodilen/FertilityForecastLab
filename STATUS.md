# Implementation status — 0.1.0

## Implemented and locally checked

- Weighted female-agent fertility microsimulation reconstructed from the high-level design in Makarov et al. (2023).
- WPP2024 manifest-based downloader and single-age ASFR / female exposure / female mortality data preparation.
- Empirical TFR source preservation and annual-median harmonization.
- Origin-specific BayesTFR input generation with interior-only interpolation and country-specific `last.observed`.
- Importers for recorded NeuralTFR forecasts and BayesTFR user-friendly projection summaries.
- Common forecast schema, pooled scoring, country-paired bootstrap and Holm adjustment.
- 16 Python unit tests pass; 12 command-line help smoke tests pass.

## Not yet executed

- The official WPP files have not been downloaded in this build environment: DNS resolution for `population.un.org` is unavailable.
- The empirical panel has not been materialized from the pinned NeuralTFR checkout in this environment.
- NeuralTFR has not been retrained here; its upstream recorded forecasts are the intended first benchmark input.
- BayesTFR MCMC has not been run here; R and the R package dependencies are not installed in this environment.
- No full-world ABM runs or comparative performance results have been produced.

## Scientific limits

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. The current model uses explicit latent priors for reproductive behaviour and socio-economic characteristics and omits partner matching, migration and the paper's complete country-agent dynamics. It cannot yet be described as equal to or better than NeuralTFR. That claim requires full historical backtests and calibration against observed microdata.
