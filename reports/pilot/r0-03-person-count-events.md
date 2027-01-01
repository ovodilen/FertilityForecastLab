# R0-03 candidate pilot — compressed person-count events

**Status:** exploratory candidate result; R0-03 is not accepted.  
**Snapshot:** 2027-01-01.  
**Roadmap:** R0-03, R0-04, R1-05, R1-07.  
**Audit findings:** F-02, F-16 and the pilot-report semantics issue F-17.

## Executive interpretation

The R0-03 candidate improves point-forecast error on this small five-country pilot but its process-only prediction intervals nearly collapse. The candidate's nominal 80% interval covers only **0.44%** of outcomes; its nominal 95% interval covers only **1.33%**. Winkler interval scores are substantially worse than the R0-02 stock-based baseline.

This is not a successful probabilistic fertility forecast and must not be used as one. The result is useful because it exposes a missing uncertainty component: event-process randomness across real person counts is very small at national TFR scale when the initial population and latent states are held fixed. The previous weighted-representative design had exaggerated or resolution-dependent variation. The model now needs explicit initial-state, parameter, prior, data and structural uncertainty, not a return to artificial representative-level event noise.

## Experiment provenance

| Item | R0-02 baseline | R0-03 candidate |
|---|---|---|
| Workflow | [53055992106](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106) | [53058405979](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53058405979) |
| Artifact | [18366354553](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106/artifacts/18366354553) | [18368257265](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53058405979/artifacts/18368257265) |
| Git revision | `19585ace329e893fd182121d413776a4d7ce496b` | `3a0aeaba02e3e96a112f6a8a197c3400a80a2502` |
| Event mechanism | Weighted-representative events | Binomial events over compressed real-person counts |
| Initial latent states | Resampled inside each process replicate | One fixed latent population per country/origin |
| Event replicates | 10 | 10 |
| Prototypes per age | 32 | 32 |
| Countries | CHN, IND, NGA, RUS, USA | Same |
| Origins and horizon | 1995, 2000, 2006; 15 leads | Same |

Both forecast sets have 225 observed cells and all 225 cells match exactly by ISO3, origin, target year and TFR. The empirical target CSV SHA-256 is identical:
`effd2699ad063ab1d800fafe90c28f97cff53a490fc9b7e2f21f41a4584b60bf`.

NeuralTFR forecast input SHA-256 is identical:
`d909bb3220544eb19f797232c153d45b67dd237dfd4e905c2b377bc1b529fdb9`.

The three BayesTFR summary input hashes are also identical:
- 1995: `35089110245c484d183015214687578a11a6143a466a950bfcc539b588ff44f9`
- 2000: `0f51b0b8a0a277343998e5d74b425f03d1032e439de70ef6b2ce0ca4f5ac9013`
- 2006: `b2de0398123f54771e9920e58ac2fa4ce872fd407d96cecf78e60760d4c97ffc`

The WPP panel file SHA differs because row serialization/order differs. A canonical sort by `loc_id, year, age` was checked in the source audit; the normalized WPP values used by both runs are equal. The different raw file SHA should not be misread as a source-vintage change.

## Scores on the exact common cohort

| Metric | R0-02 | R0-03 | R0-03 minus R0-02 | Interpretation |
|---|---:|---:|---:|---|
| MAE | 0.286600 | **0.269764** | −0.016837 | Better point accuracy |
| RMSE | 0.359338 | **0.348355** | −0.010983 | Better point accuracy |
| sMAPE | 13.8879% | **13.3970%** | −0.4909 pp | Better point accuracy |
| Bias | −0.061311 | −0.061969 | −0.000658 | Similar underprediction |
| 80% coverage | 50.67% | **0.44%** | −50.22 pp | Severe failure |
| 95% coverage | 64.89% | **1.33%** | −63.56 pp | Severe failure |
| Mean 80% interval width | 0.525661 | **0.002100** | −0.523560 | Intervals collapsed |
| Mean 95% interval width | 0.705667 | **0.002835** | −0.702832 | Intervals collapsed |
| Winkler 80 | **1.520965** | 2.689516 | +1.168551 | Worse |
| Winkler 95 | **3.467900** | 10.737998 | +7.270099 | Much worse |

The new event-process intervals are roughly three thousandths of a TFR point wide. That is not a usable representation of total forecast uncertainty.

## Scores by forecast origin

| Origin | Version | MAE | RMSE | Coverage 80% | Coverage 95% |
|---:|---|---:|---:|---:|---:|
| 1995 | R0-02 | 0.214434 | 0.268342 | 65.33% | 80.00% |
| 1995 | R0-03 | **0.184922** | **0.251377** | 1.33% | 4.00% |
| 2000 | R0-02 | 0.337488 | 0.420742 | 44.00% | 54.67% |
| 2000 | R0-03 | **0.326983** | **0.418842** | 0.00% | 0.00% |
| 2006 | R0-02 | 0.307879 | 0.371942 | 42.67% | 60.00% |
| 2006 | R0-03 | **0.297386** | **0.354168** | 0.00% | 0.00% |

Point errors improved for all three origins. The process-only intervals failed at every origin.

## Country-level paired MAE

| ISO3 | R0-02 | R0-03 | Difference |
|---|---:|---:|---:|
| CHN | 0.233011 | **0.214654** | −0.018357 |
| IND | 0.305606 | **0.304886** | −0.000720 |
| NGA | 0.390300 | **0.340932** | −0.049368 |
| RUS | **0.335485** | 0.350676 | +0.015191 |
| USA | 0.168601 | **0.137670** | −0.030931 |

Country-macro MAE difference (R0-03 minus R0-02) is −0.016837 TFR. A 200,000-replicate whole-country bootstrap gives a 95% interval of **[−0.035951; +0.002462]** and bootstrap probability of lower country-macro MAE for R0-03 of **95.99%**. There are only five independent country clusters; the interval includes zero, so this is not a statistically established accuracy gain and it cannot support a global claim.

## Why this is not a clean one-factor experiment

Two scientifically motivated changes occur between these runs:

1. weighted-representative birth/death events were replaced by binomial events over actual integer people in compressed state groups;
2. initial latent-state populations were fixed once per country/origin and reused across event replicates, instead of being re-sampled inside each replicate.

Thus the point/interval changes cannot be attributed solely to the event-unit correction. The second change deliberately separates process variation from latent-initialization variation. The new intervals are **conditional on one sampled initial latent-state composition**. A separate nested experiment is needed to quantify uncertainty in that initial composition and combine it with event/process uncertainty.

The first data-pilot artifact (run 53058405979) contained a misleading README label from a hard-coded report template. The R0-03 forecast rows were generated by the candidate implementation at revision `4a99c461a722265e15db5be6eb38921e7c114f1f`, as confirmed by inspecting the source at that exact SHA. A corrective data-pilot run [53059647563](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53059647563) now passes explicit `--abm-event-semantics person-count` and `--initial-state-policy fixed-country-origin` settings. Its downloaded artifact was inspected: the README correctly identifies the implementation, and its ABM forecast CSV is byte-identical to the first run's file (SHA-256 `ecaff1e3a4aef6996bd21319487b0707cfbb819002cc9cc106ad1a1683d64ec5`). This corrected run and artifact are the provenance cited in the table above. See audit finding F-17.

## Consequences for roadmap

- **R0-03 remains IN PROGRESS.** Person-count events are implemented, but prototype-resolution sensitivity (8/16/32/64/128) and event-variance calibration against empirical births/deaths still need to complete. Poisson parity initialization remains unresolved (F-03).
- **R0-04 becomes even more important.** A complete forecast distribution must combine process variation with initial-state composition, behavioural parameters, priors, data-vintage, migration and structural uncertainty. Do not widen intervals arbitrarily or return to artificial representative-event noise.
- **R1-05 remains OPEN.** Use proper scores (pinball/WIS/CRPS), interval coverage, sharpness and country/horizon strata. Point MAE improvements are insufficient when calibration collapses.
- **R1-07 remains IN PROGRESS.** The artifact for the original R0-03 pilot had a semantic-label bug; subsequent pilot reports now receive explicit implementation and initialization metadata.

## Reproduction

The original artifacts are linked in the provenance table. The current report's calculations use the common observed panel and the two `forecasts/abm_backtest.csv` files, joined by `iso3, origin, year, tfr`. The whole-country bootstrap uses the five country-level MAE differences (200,000 resamples; seed 20270101). See the adjacent machine-readable CSVs and comparison manifest.
