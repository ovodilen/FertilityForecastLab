# Russia ABM fertility-source sensitivity, 2024–2036

**Status:** completed controlled scenario experiment; not a validation or accuracy ranking.

## Question

How much does the Russian ABM trajectory change when its fertility input is taken from native WPP2024 age-specific rates, the HSE Russian Fertility Database (RFD), or the project's former empirical-TFR calibration?

## Design

All four runs use the same ABM v0.2 implementation and behavioural priors, forecast origin 2023, WPP2024 female exposure, WPP2024 Medium female mortality, seed `20261229`, 32 representative agents per age, 200 stochastic replicates and forecast years 2024–2036.

| Variant | Fertility input | Role |
|---|---|---|
| Legacy WPP + empirical | WPP age profile scaled to the pinned empirical TFR series | Audit of the previous project baseline |
| Native WPP | WPP2024 ASFR without external TFR rescaling | Native WPP baseline |
| Native HSE | HSE RFD all-birth ASFR without rescaling | Native HSE source scenario |
| HSE level-matched | HSE age schedule multiplied by one constant so its 2023 TFR equals native WPP | Isolates age-pattern and trend differences conditional on a common starting TFR |

## Reconciliation at the 2023 origin

| Input | TFR (sum of ASFR, ages 15–49) |
|---|---:|
| Native WPP2024 | 1.448463 |
| Pinned empirical portal record used by the legacy baseline | 1.494468 |
| Native HSE RFD all-birth ASFR | 1.394056 |
| HSE RFD after level matching to native WPP | 1.448463 |

The 2023 empirical portal record in the legacy baseline is tagged **Estimate**, not **Register**. It should not be described as a registered-birth observation.

The HSE level-matching multiplier is **1.039027844**. It is applied uniformly to the HSE age rates and years in the schedule. It preserves relative age pattern and historical trend, but does not harmonize territory definitions or other source differences.

## 2036 ABM median TFR

| Variant | Median TFR |
|---|---:|
| Legacy WPP + empirical | 1.5091 |
| Native WPP2024 | 1.4492 |
| Native HSE RFD | 1.3906 |
| HSE RFD, WPP-level matched | 1.4548 |

## Source effects over 2024–2036

| Contrast | Difference in 2036 median | Mean absolute annual median difference | Maximum absolute annual median difference |
|---|---:|---:|---:|
| Native HSE minus native WPP | −0.0586 | 0.0465 | 0.0651 |
| Level-matched HSE minus native WPP | +0.0056 | 0.0104 | 0.0334 |
| Legacy WPP + empirical minus native WPP | +0.0598 | 0.0541 | 0.0766 |

The main result is that the **native HSE trajectory is lower largely because its 2023 starting TFR is lower** than the native WPP value. Once the HSE schedule is level-matched to WPP in 2023, the 2036 median differs by only +0.0056 TFR points, and the mean absolute annual median difference over 2024–2036 is 0.0104. Differences remain, so the age schedule and historical trend are not identical, but the raw 0.0586-point 2036 gap should not be interpreted as a pure age-pattern effect.

## Interpretation limits

- This is a controlled sensitivity experiment, not evidence that HSE or WPP forecasts are more accurate. It does not compare the trajectories with independent registered-birth outcomes after 2023.
- HSE RFD describes Russia within borders as of 17 March 2014; WPP2024 uses its own territorial definitions. The two inputs are not fully harmonized.
- The youngest HSE field is a combined **15-and-younger** group, represented in the ABM age-15 slot; HSE ages 16–49 are single-year groups. This is not a perfectly identical age classification to a single-age WPP schedule.
- The legacy empirical portal value is tagged Estimate. The legacy scenario is retained for audit, not treated as the authoritative native-source baseline.
- The simulation intervals describe stochastic ABM variation conditional on fixed behavioural priors and model structure. They do not include uncertainty in parameters, priors, migration, input data revisions or model structure.
- **No NES/RusFMD observations were used in this experiment.** PR #10 added a local-only NES importer, but the original NES TXT data were not available to the run and must not be published or transferred under the provider's agreement. The current comparison uses HSE RFD and WPP2024.

## Reproducibility and attribution

The four-variant run and its downloadable artifact are available from [GitHub Actions run 52598199418](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52598199418). The artifact includes the annual medians, means, 80% and 95% simulation intervals, pairwise differences, forecasts and an input-hash manifest.

Sources:
- United Nations DESA, Population Division, [World Population Prospects 2024](https://population.un.org/wpp/) (CC BY 3.0 IGO).
- HSE University, [Russian Fertility Database](https://demogr.hse.ru/RFD/) (CC BY 4.0); cite Churilova et al. (2024), [Population and Economics, 8(4), 138–149](https://doi.org/10.3897/popecon.8.e135073).
- The legacy empirical input comes from the pinned [FaMori/NeuralTFR](https://github.com/FaMori/NeuralTFR) source checkout; it remains an audit comparator.
