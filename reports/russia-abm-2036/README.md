> **Archived implementation note (2027-01-01):** these runs predate the R0-02 correction separating WPP population stocks from person-year exposure. Their numerical results are audit baselines, not validation of the corrected ABM.

# Russia: ABM fertility-source comparison, 2024–2036

## Experimental design

All four runs use the same R0-03 compressed person-state ABM implementation and behavioural priors, forecast origin 2023, WPP2024 female population stocks at the origin and WPP2024 Medium female mortality. Simulated person-years are approximated from the starting stock and age-specific `qx` as `stock × (1 − qx/2)`; this assumes deaths are uniformly distributed within each annual step and omits migration. Seed: 20261229; 32 latent-state prototypes per age; 200 person-count event-process replicates; forecast horizon 2024–2036.

Birth and survival events are binomial draws over the integer number of real women in each compressed latent-state group; no event is multiplied by a synthetic representative weight. The latent-state population is sampled once for Russia at origin 2023 and reused across all process replicates. The intervals are conditional on that one sampled state and exclude uncertainty in its composition.

| Variant | Fertility input | Purpose |
|---|---|---|
| Legacy WPP + empirical | WPP age profile scaled to the pinned NeuralTFR/UN empirical TFR series | Preserve the previous project baseline for audit |
| Native WPP | WPP2024 ASFR without external TFR rescaling | Native WPP source baseline |
| Native HSE | HSE RFD all-birth ASFR without rescaling | Native HSE source scenario |
| HSE level-matched | HSE RFD age schedule multiplied by one constant so its 2023 TFR equals native WPP 2023 TFR | Compare age profile/trend conditional on a common 2023 TFR level |

## 2023 input reconciliation

| Input | TFR / ASFR sum |
|---|---:|
| Native WPP2024 ASFR, ages 15–49 | 1.448463 |
| Legacy UN empirical portal value used by the prior WPP baseline | 1.494468 |
| Native HSE RFD all-birth ASFR, ages 15–49 | 1.394056 |
| HSE RFD after level matching to native WPP | 1.448463 |

The legacy baseline's 2023 UN empirical portal record is tagged Estimate in the pinned input. It is not labelled as a registered-birth (Register) observation. The report keeps this older calibration as an audit comparator, but does not treat it as the native WPP2024 level.

The HSE level-matching multiplier is 1.039027844. It is applied uniformly to every HSE age rate and historical year; it preserves the HSE relative age pattern and time trend but does not remove the provider's territorial-definition difference.

The youngest HSE field is the provider's 15-and-younger group, represented in the ABM age-15 slot; ages 16–49 are single-year groups. HSE RFD describes Russia in borders before 17 March 2014, whereas WPP2024 population stocks and mortality use the WPP territorial definition. Even the level-matched comparison is therefore a source-sensitivity experiment, not a fully harmonized territorial forecast.

## Median TFR in 2036

| Variant | Median TFR |
|---|---:|
| Legacy WPP + empirical | 1.5091 |
| Native WPP2024 | 1.4492 |
| Native HSE RFD | 1.3906 |
| HSE RFD, WPP-level matched | 1.4548 |

## Source effects

| Contrast | 2036 median difference | Mean absolute annual median difference, 2024–2036 | Maximum absolute annual median difference |
|---|---:|---:|---:|
| Native HSE minus native WPP | -0.0586 | 0.0465 | 0.0651 |
| Level-matched HSE minus native WPP | +0.0056 | 0.0104 | 0.0334 |
| Legacy WPP+empirical minus native WPP | +0.0598 | 0.0541 | 0.0766 |

The level-matched contrast is the more informative test of differences in age pattern and historical trend, conditional on a common 2023 TFR. The native-source contrast combines differences in both level and age-specific schedule. The legacy contrast quantifies how much the previous external empirical TFR calibration changes the WPP baseline.

Annual medians, means, 80% and 95% simulation intervals, and all pairwise differences are in russia_abm_four_variant_comparison_2024_2036.csv.

## Mean 80% interval width, 2024–2036

| Variant | Mean q90 − q10 |
|---|---:|
| Legacy WPP + empirical | 0.003404 |
| Native WPP | 0.003321 |
| Native HSE | 0.003240 |
| HSE level-matched | 0.003220 |

## Interpretation limits

These are controlled source-sensitivity scenarios, not a validation of future accuracy. The intervals are process-only and conditional on the fixed sampled latent-state population and fixed behavioural priors; they do not include uncertainty in initial-state composition, behavioural parameters, priors, data vintage, migration or model structure. The very narrow interval widths above must not be interpreted as total predictive uncertainty. HSE territory and age-group definitions are not identical to WPP2024. The level-matched HSE series is a derived sensitivity input, not a separately published HSE series.

## Reproducibility

- Workflow run: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52518336715
- Code commit used by the run: 0705199718209b0f39deeebcb0ddeb93be8820c6
- Run artifact SHA-256: cb1f9d827bc516af4f24e6f908f03725f210b7b210f223f567edb84cc9c57018
- Full artifact includes each of the four forecast CSV files and the input/output hash manifest.
