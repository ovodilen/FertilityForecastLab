# Implementation status — ABM v0.2 / project v0.1.0

## Implemented and checked

- WPP2024 downloader driven by the official UN catalogue; streams selected columns in chunks and records the catalogue and input SHA-256 hashes.
- WPP single-age female ASFR, female exposure and female mortality panel builder.
- Togo's 19 January 2026 WPP interim exposure update applied by UN location ID, year and single age. Fertility and mortality rates remain unchanged according to the official UN release note.
- Empirical TFR source preservation, projection-row exclusion where flagged, annual-median harmonization, and raw retention of unmatched locations.
- ABM v0.2 uses integer representative-agent counts and per-agent expansion weights. Birth and survival events are sampled at representative-agent level; state compression preserves the unit expansion weight.
- ABM WPP age schedules are harmonized to observed empirical TFR through each forecast origin; future TFR values are excluded from historical calibration.
- Historical ABM mode holds mortality at the origin schedule; the 2023–2100 scenario passes WPP2024 Medium future female qx.
- NeuralTFR and BayesTFR forecast importers, common-cohort scoring, and country-paired bootstrap/Holm comparisons.
- Long-run runner and report now exist: BayesTFR 2023–2100, ABM 2023–2100, and direct NeuralTFR 2023–2038.
- **22 Python tests passed** on the v0.2 implementation and long-run scenario runner in GitHub Actions.

## Superseded historical baseline (ABM v0.1)

The original five-country WPP2024 pilot completed successfully using the old aggregate-population sampling implementation:

https://github.com/ovodilen/FertilityForecastLab/actions/runs/52398495364

Its data preparation and comparator imports remain valid, but its ABM point/interval results are not the current v0.2 results. The old report is retained for audit only. A new historical pilot using v0.2 is in progress:

https://github.com/ovodilen/FertilityForecastLab/actions/runs/52399974797

## Long-run experiment status

The 2023–2100 workflow is in progress:

https://github.com/ovodilen/FertilityForecastLab/actions/runs/52399974682

Planned outputs are a full BayesTFR posterior through 2100 with Phase II/III diagnostics, a 20-replicate ABM run with WPP2024 Medium mortality, and the recorded NeuralTFR direct forecast ending in 2038. The artifact is published only after all steps complete successfully.

## Not yet established

- No result proves the ABM matches or outperforms NeuralTFR or BayesTFR.
- The historical ABM v0.2 rerun is still needed before the previous v0.1 scores can be superseded with current results.
- The five-country diagnostic cohort is too small for strong inferential conclusions.
- The ABM's education, income, housing and reproductive-behaviour attributes still use explicit latent priors; they are not estimated from a harmonized global microdata panel.
- Partner formation, family/kinship networks, endogenous migration and the complete socio-economic country-agent system in the paper are not implemented.
- ABM intervals still omit behavioural-parameter, data-vintage, migration and model-structure uncertainty.
- WPP2024 history is a current revised data vintage, not a fully archived real-time vintage backtest.

## Scientific status

The agent model is a fertility-focused reconstruction, not the original authors' 193-country digital twin. The paper does not disclose its full birth-probability equations, parameter estimates, initial micro-population or source code. Any statement of parity with or superiority to published NeuralTFR must be supported by completed, leakage-controlled historical backtests and independent behavioural calibration.
