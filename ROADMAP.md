# FertilityForecastLab — scientific roadmap

**Roadmap baseline:** 2027-01-01  
**Reference branch:** `main` at `eb27810bdba7328776044db3dd63399d977dae20`  
**Purpose:** build the most accurate, calibrated, demographically coherent and independently validated fertility-forecasting system possible. The objective is not to maximize model count or complexity.

This file is the project's source of truth for research priorities. Every implementation PR must cite one or more roadmap IDs, update their status, add evidence (tests, backtest artifact, data manifest or paper), and record any newly discovered limitations. Do not mark an item complete because code runs or CI is green: completion requires the scientific acceptance gate below.

## Operating rules — use this roadmap in every development cycle

1. Before changing model code or data, read this file and `docs/audit_findings.md`; identify the relevant roadmap ID and the expected scientific effect.
2. State the estimand, target population, forecast origin, information set, horizon and source vintage before implementation.
3. Keep observed counts, estimates, provisional data, projections, nowcasts and scenarios distinct in schemas and outputs.
4. Never compare a partial-year count with a full-year forecast as though the periods matched. Prefer equal reference windows; otherwise label a nowcast and disclose the extrapolation model.
5. Every model change needs a leakage audit, deterministic tests, a matched baseline, country-level results, horizon-level results and uncertainty diagnostics.
6. A model is not a winner because it has the lowest pooled MAE. Compare point accuracy, calibration, sharpness, proper scores, country coverage, exposure-weighted performance and robustness across demographic regimes.
7. Do not tune on the final test period. Reserve temporal and country-held-out test sets; use repeated rolling origins and repeated country partitions.
8. Preserve source, release, retrieval date, reference period, geographic scope, status, units, transformation and SHA-256 for every data asset.
9. Keep restricted source observations out of public Git and public artifacts. Preserve compliant aggregate diagnostics and attribution.
10. Update this roadmap, `docs/audit_findings.md`, `STATUS.md` and relevant model/data documentation in the same PR as each material improvement.

## Definition of success

The project should forecast a coherent set of related demographic outcomes, not only one TFR number:

- age-specific fertility rates (ASFR) by single year of maternal age;
- period TFR derived consistently from ASFR;
- births by maternal age and, where supported, birth order;
- annual live-birth counts;
- mean age at childbearing and tempo-adjusted indicators where identifiable;
- cohort fertility/completed cohort fertility as a separate estimand;
- uncertainty distributions with calibrated coverage and good proper scores.

For annual births, the accounting identity is:

`B_t = sum_a(ASFR_{a,t} * E_{a,t})`

where `E` is the compatible female exposure for the same age, year, geography and population definition. Population projections must additionally reconcile births, deaths and migration through a cohort-component framework.

A "best model" claim requires repeated out-of-time superiority over strong simple baselines and leading published methods, with no material calibration failure and no hidden loss of country coverage.

## Priority roadmap

Status values: **OPEN**, **IN PROGRESS**, **BLOCKED**, **VALIDATION**, **DONE**. Status changes require evidence.

| ID | Priority | Status | Work package | Scientific acceptance gate |
|---|---|---|---|---|
| R0-01 | P0 | IN PROGRESS | Measurement model and source harmonization for observed TFR/births | Source-level errors, revisions, territorial scope and status are represented; no blind pooling of incompatible estimates |
| R0-02 | P0 | IN PROGRESS | Separate population stocks from person-year exposure in ABM and demographic database | Population transitions use stocks; rates use matched exposures; accounting checks pass |
| R0-03 | P0 | IN PROGRESS | Replace weighted-representative event draws with compressed person-count events; calibrate parity initialization | Birth/death trials are over integer people, not prototype weights; initial latent state is fixed across process replicates; population totals reconcile; outputs are stable across 8/16/32/64/128 prototype resolutions; age-parity distributions use validated same-origin HFD/census evidence where available with explicit fallback and source/licence provenance; parity fallback and top-code sensitivity are quantified; event variance is checked against observed counts |
| R0-04 | P0 | IN PROGRESS | Full uncertainty decomposition for ABM | Separate event/process, initial latent-state, behavioural-parameter, prior, data-vintage, migration and structural uncertainty; evaluate total predictive intervals with proper scores and out-of-sample calibration |
| R0-05 | P0 | IN PROGRESS | 2026 observed births versus UN WPP2024 monitoring | Country-period snapshots with official sources, comparable windows and transparent nowcasts; no false global actual |
| R1-01 | P1 | OPEN | Build ASFR-first forecasting target and coherent age-specific decoder | Forecast TFR equals sum of single-age ASFR under declared age support; births reconcile with exposures |
| R1-02 | P1 | OPEN | Add tempo/quantum and parity-progression components | Period TFR, cohort fertility and birth-order outcomes remain distinct and are jointly checked against data |
| R1-03 | P1 | OPEN | Vintage-frozen historical backtesting | Every input vintage available at each origin is reproducible; revised-vintage results remain separately labelled |
| R1-04 | P1 | OPEN | Expand rolling-origin and country/region validation | Broad set of origins and demographic regimes; repeated holdouts; country-cluster inference |
| R1-05 | P1 | OPEN | Proper probabilistic evaluation and distribution calibration | Pinball/WIS/CRPS, PIT/quantile reliability, interval width and country/horizon strata are reported |
| R1-06 | P1 | OPEN | Add strong demographic baselines | Persistence, drift, frozen ASFR, ASFR trend and cohort-component baselines included on matched samples |
| R1-07 | P1 | IN PROGRESS | Run-scoped result and artifact integrity | Every uploaded table/report is regenerated from the same run's forecasts and observed panel; no stale checked-in outputs are bundled with current metrics |
| R2-01 | P2 | OPEN | Cohort-component population forecast layer | Births, deaths, migration and age-sex stocks reconcile annually |
| R2-02 | P2 | OPEN | Phase-aware long-run fertility transition model | Long-run levels and transitions are estimated, stress-tested and validated on pseudo-historical forecasts |
| R2-03 | P2 | VALIDATION | FertilityForecastStack | Additional rolling origins, repeated country holdouts and proper-score ensemble calibration establish robust gain |
| R2-04 | P2 | VALIDATION | FertilityFusionNet | Full model beats persistence, static ablation and leading external baselines on a matched untouched cohort |
| R2-05 | P2 | IN PROGRESS | Reproducible, source-aware demographic database | Data releases and source manifests rebuild the model panels without license violations |
| R3-01 | P3 | OPEN | Add individual-level and parity-specific evidence to ABM | Survey weights, harmonization and selection uncertainty documented; country parameters validated |
| R3-02 | P3 | OPEN | Independent scientific replication and model-card publication | Full model cards, preregistered evaluation, reproducible artifacts and sensitivity analysis |

The detailed R0-04 protocol is in [docs/abm_uncertainty_decomposition.md](docs/abm_uncertainty_decomposition.md). It distinguishes process, initial-state, parameter, prior, data, migration and structural uncertainty, and sets calibration and demographic-coherence gates.

## Immediate execution order

1. **R0-01 / R0-05:** maintain a country-period births monitor; validate a machine-readable input registry and a reproducible partial-year nowcast. Keep WPP2024 medium-variant values as the frozen benchmark vintage.
2. **R0-02:** validate the ABM population-stock/exposure correction on the new matched WPP panel before further behavioural additions.
3. **R0-03 / R0-04:** validate the compressed person-count event candidate across prototype resolutions and demographic event data; then complete uncertainty decomposition before treating ABM intervals or long-run scenarios as decision-grade.
4. **R1-01 / R1-02:** make ASFR and births first-class model outputs; keep TFR as a derived indicator.
5. **R1-03–R1-07:** strengthen temporal validation, probabilistic evaluation, demographic baselines and run-scoped artifact integrity before promoting any model or changing ensemble weights.
6. Revisit long-run mechanisms, the neural architecture and the ensemble only after the data and evaluation gates are satisfied.

## Review checklist for each PR

- [ ] Roadmap ID(s) and linked finding(s) are named in the PR.
- [ ] Estimand and source/population definitions are explicit.
- [ ] No future target, revised future vintage or projection leaks into training features.
- [ ] Unit, age support, geography and time-window checks are tested.
- [ ] A matched baseline and exact common cohort are used.
- [ ] Results are broken down by origin, horizon, country and relevant fertility regime.
- [ ] Probabilistic outputs are evaluated with proper scores and calibration.
- [ ] Input/output manifests and hashes are retained.
- [ ] Tests pass on the PR head; expensive scientific workflows are distinguished from unit tests.
- [ ] `ROADMAP.md`, `docs/audit_findings.md` and `STATUS.md` are updated.

## Decision policy

No method is designated the winner based on one benchmark, a single modern year, a small cohort, model complexity or a successful CI run. A candidate is promoted only after repeated untouched evaluations show a stable improvement over the best available baseline and the gain is not purchased by poorer calibration, reduced coverage or demographic incoherence.
