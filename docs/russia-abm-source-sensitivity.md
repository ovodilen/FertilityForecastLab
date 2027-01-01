# Russia ABM fertility-source sensitivity, 2024–2036

> **Archived baseline:** this experiment predates both the R0-02 population-stock/person-year-exposure correction and the R0-03 person-count event correction. Its numerical trajectories must not be used as evidence for the current ABM candidate. The current R0-03 four-source experiment is in [reports/russia-abm-2036/README.md](../reports/russia-abm-2036/README.md), with artifact provenance recorded in [run_manifest.json](../reports/russia-abm-2036/run_manifest.json).

**Status:** completed controlled scenario experiment under the independent country-origin-replicate seed scheme; not a validation or accuracy ranking.

## Question

How much does the Russian ABM trajectory change when its fertility input is taken from native WPP2024 age-specific rates, the HSE Russian Fertility Database (RFD), or the project's former empirical-TFR calibration?

## Design

All four historical runs use the pre-R0-02 ABM implementation and behavioural priors, forecast origin 2023, WPP2024 female exposure as the initial weighted stock, WPP2024 Medium female mortality, base seed `20261229`, 32 representative agents per age, 200 stochastic replicates and forecast years 2024–2036. These numbers are retained as an audit baseline and are not validation results for the corrected stock-based implementation. Each replicate stream is deterministically derived from the base seed, ISO3, origin and replicate index. Therefore, a given country-origin-replicate stream is shared across the four fertility variants, while separate countries/origins use distinct streams.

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
| Legacy WPP + empirical | 1.4770 |
| Native WPP2024 | 1.4306 |
| Native HSE RFD | 1.3836 |
| HSE RFD, WPP-level matched | 1.4385 |

## Source effects over 2024–2036

| Contrast | Difference in 2036 median | Mean absolute annual median difference | Maximum absolute annual median difference |
|---|---:|---:|---:|
| Native HSE minus native WPP | −0.0470 | 0.0494 | 0.0849 |
| Level-matched HSE minus native WPP | +0.0079 | 0.0182 | 0.0312 |
| Legacy WPP + empirical minus native WPP | +0.0464 | 0.0495 | 0.0892 |

The main result is that the **native HSE trajectory is lower largely because its 2023 starting TFR is lower** than the native WPP value. Once the HSE schedule is level-matched to WPP in 2023, the 2036 median differs by only +0.0079 TFR points, and the mean absolute annual median difference over 2024–2036 is 0.0182. Differences remain, so the age schedule and historical trend are not identical, but the raw 0.0586-point 2036 gap should not be interpreted as a pure age-pattern effect.

## Seed-scheme sensitivity

The previous four-variant run used the former shared-seed sequence and produced a different median path. Comparing each updated scenario with the previous run on the same variant gives a mean absolute annual median-path change of 0.0130 (legacy), 0.0155 (native WPP), 0.0110 (native HSE), and 0.0164 (level-matched HSE) TFR points; maximum annual differences range from 0.0313 to 0.0338. The 200-replicate scenarios are therefore less sensitive than the 10-replicate pilot, but their realized medians are not identical under a new stream allocation. These are differences between two random realizations, not an estimate of forecast error or a direct coverage test.

## Interpretation limits

- This is a controlled sensitivity experiment, not evidence that HSE or WPP forecasts are more accurate. It does not compare the trajectories with independent registered-birth outcomes after 2023.
- HSE RFD describes Russia within borders as of 17 March 2014; WPP2024 uses its own territorial definitions. The two inputs are not fully harmonized.
- The youngest HSE field is a combined **15-and-younger** group, represented in the ABM age-15 slot; HSE ages 16–49 are single-year groups. This is not a perfectly identical age classification to a single-age WPP schedule.
- The legacy empirical portal value is tagged Estimate. The legacy scenario is retained for audit, not treated as the authoritative native-source baseline.
- The simulation intervals describe stochastic ABM variation conditional on fixed behavioural priors and model structure. They do not include uncertainty in parameters, priors, migration, input data revisions or model structure. A separate nested 10/50/100/250/500 replicate experiment is now running to assess numerical quantile stability.
- **No NES/RusFMD observations were used in this experiment.** PR #10 added a local-only NES importer, but the original NES TXT data were not available to the run and must not be published or transferred under the provider's agreement. The current comparison uses HSE RFD and WPP2024.

## Reproducibility and attribution

The current independent-seed four-variant run and its downloadable artifact are available from [GitHub Actions run 52614015439](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439) ([artifact](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52614015439/artifacts/18184307041)). The previous shared-seed run remains available at [run 52598199418](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52598199418). The current artifact includes annual medians, means, 80% and 95% simulation intervals, pairwise differences, forecasts and an input-hash manifest.

Sources:
- United Nations DESA, Population Division, [World Population Prospects 2024](https://population.un.org/wpp/) (CC BY 3.0 IGO).
- HSE University, [Russian Fertility Database](https://demogr.hse.ru/RFD/) (CC BY 4.0); cite Churilova et al. (2024), [Population and Economics, 8(4), 138–149](https://doi.org/10.3897/popecon.8.e135073).
- The legacy empirical input comes from the pinned [FaMori/NeuralTFR](https://github.com/FaMori/NeuralTFR) source checkout; it remains an audit comparator.
