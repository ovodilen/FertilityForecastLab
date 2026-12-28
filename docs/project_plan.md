# Development plan

## Milestone 0.1 — reproducible core

- [x] Pin NeuralTFR upstream commit and document its 15-year horizon.
- [x] Define WPP2024 single-age data inputs and build script.
- [x] Implement weighted female-agent birth simulation.
- [x] Define common forecast metrics and forecast schema.
- [x] Add BayesTFR runner and reproducibility manifest.
- [x] Add NeuralTFR and BayesTFR forecast adapters to a shared quantile schema.
- [x] Add annual-median empirical TFR harmonization and origin-specific BayesTFR input builder.
- [x] Add common-cell country-paired bootstrap and Holm-adjusted comparisons.
- [ ] Execute complete WPP download and validate all country/age joins (blocked in the current build environment by unavailable DNS/network access).
- [ ] Build common empirical-TFR panel from pinned NeuralTFR repository.
- [ ] Run pilot for Russia, China, United States, and selected low-fertility / high-fertility countries.
- [ ] Compare backtest scores to the recorded NeuralTFR and BayesTFR results.

## Milestone 0.2 — proper calibration and comparison

- Estimate/validate latent-agent coefficients against harmonized survey data.
- Add country-specific urban, income, education and housing trajectories with provenance.
- Implement group-paired bootstrap and Holm-adjusted comparisons.
- Add full-world parallel run with deterministic per-country seeds.
- Add uncertainty decomposition: parameter, initial population, stochastic birth events and data source.

## Milestone 0.3 — full paper-inspired system

- Add partner / male agents and union formation/dissolution.
- Add kinship and peer-network structure.
- Add age-, sex- and fertility-selective international migration.
- Add the paper's regionalization and de-urbanization experiments as separately parameterized scenarios.
- Compare simulated total population as a secondary outcome, without using it to claim TFR forecast skill.
