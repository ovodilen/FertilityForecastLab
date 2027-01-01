# ABM forecast uncertainty decomposition

**Roadmap:** R0-04  
**Status:** phase-one engine merged in PR #52 (main commit `2e905bb059c96845a5e19572453e65c36192c0b8`). Its main-branch 50×20 workflow is running; inspect the artifact and historical calibration before treating the first two variance components as validated. Full parameter/hyperprior/data/migration/structure uncertainty and out-of-sample total-interval calibration remain OPEN.  
**Motivation:** the first R0-03 person-count pilot produced more accurate point forecasts on five countries, but the process-only 80%/95% intervals had only 0.44%/1.33% empirical coverage and mean widths of 0.00210/0.00284 TFR. The intervals condition on one sampled latent-state population and therefore omit a major source of variation.

## 1. Do not mix the uncertainty sources

For country (c), forecast origin (o), horizon (h), let (Y_{c,o,h}) denote a future fertility outcome such as period TFR, ASFR at a maternal age, or live births.

The ABM contains several distinct stochastic or epistemic sources:

1. **Event/process uncertainty (R):** births, survival and other events conditional on one fixed population state and parameter set.
2. **Initial-state uncertainty (S):** uncertainty in the sampled latent-state composition (parity, desired family size, education, income, housing and behaviour) compatible with observed age-specific population stocks.
3. **Behavioural-parameter uncertainty (Theta):** uncertainty in coefficients, intercepts, age-specific effects and transition parameters.
4. **Prior/hyperparameter uncertainty (P):** uncertainty in the distributions used to generate or update latent attributes.
5. **Measurement/data uncertainty (D):** uncertainty in population stocks, ASFR, exposure, mortality, TFR targets, source definitions and historical revisions.
6. **Migration uncertainty (G):** international and internal migration by age/sex, including uncertainty in the resulting population at risk.
7. **Structural uncertainty (M):** uncertainty over alternative fertility-transition, parity-progression, tempo/quantum and event mechanisms.

These sources are not interchangeable. In particular, increasing the number of process replicates reduces Monte Carlo error in estimating (Ymid S,Theta,P,D,G,M); it does not add uncertainty about (S,Theta,P,D,G) or (M).

## 2. Nested simulation and the law of total variance

The first implementation should separate initial-state and process uncertainty.

For each country/origin:

- Draw (S_s), an initial latent-state population, for outer replicate (s=1,ldots,S).
- Conditional on (S_s), draw process replicates (R_{s,r}), (r=1,ldots,R).
- Record each outcome (Y_{s,r}) at every forecast lead.

The two-level variance decomposition is:

[
operatorname{Var}(Y)
=
mathbb{E}_{S}left[operatorname{Var}(Ymid S)ight]
+
operatorname{Var}_{S}left(mathbb{E}[Ymid S]ight).
]

The first term is within-initial-state process variation. The second term is between-initial-state variation under the assumed state distribution. In the current implementation, this is prior-induced sensitivity under generic latent priors and an approximate parity initializer, not an empirically calibrated posterior for a country's true initial composition. Both components should be published separately, along with their sum. Do not pool all draws and present one interval without reporting this decomposition.

The decomposition should then be extended hierarchically to parameter/prior draws, data-vintage/measurement draws, migration paths and structural variants. A nested Monte Carlo design or an explicitly designed variance-components experiment should avoid treating repeated draws from the same outer state as independent countries or independent forecast origins.

## 2a. Phase-one implementation

The first nested engine is implemented in `scripts/run_abm_nested_uncertainty.py`:

- 50 outer initial-state draws per country/origin;
- 20 inner event-process replicates per outer draw;
- fixed prototype count per age (32 in the standard diagnostic);
- one initial population reused across every inner process replicate;
- separate deterministic state and process seed namespaces;
- pooled predictive quantiles over all 1,000 draws per country/origin/year;
- country/origin/year variance-component tables and proper interval/point scores.

The implementation estimates the within-process component as the average sample variance across outer states. It estimates the between-state component as the sample variance of outer-state means minus the estimated within-process variance divided by the number of inner process replicates. The raw and Monte Carlo-corrected values are both retained. Negative corrected estimates are not hidden; they are flagged as a sign that the nested Monte Carlo design is underpowered for that cell. The sum of non-negative components is reported alongside the empirical variance of all pooled draws.

Automated workflow: `.github/workflows/abm-nested-uncertainty.yml`. The main-branch run [53108891113](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53108891113) uses the same five-country diagnostic sample and historical origins as the R0-03 pilot. At the latest status snapshot it had passed its unit-test and WPP-download steps and was building the WPP panel before the nested simulation. This is a phase-one decomposition of prior-induced initial-state sensitivity and process variation under fixed current priors and parameters; it is not the full R0-04 acceptance test. **Important interpretation limit:** the outer state draws are generated from the current generic synthetic priors in `configs/abm_priors.json` and the approximate parity initializer. Those priors are not calibrated from country-specific microdata or a posterior distribution of real initial parity/behavioural composition. Therefore the between-state component currently measures model sensitivity to the assumed prior and initializer; it must not be described as empirically identified uncertainty in a country's actual starting population. Country-specific parity/latent-state calibration remains necessary under F-03/F-04.

## 3. Seed and reproducibility contract

Use separate deterministic pseudorandom streams for each layer:

- initial-state seed: (operatorname{seed}(base, ISO3, origin, state_replicate));
- process seed: (operatorname{seed}(base, ISO3, origin, state_replicate, process_replicate));
- parameter/prior seed: a distinct namespace and index;
- migration/data-vintage seed: a distinct namespace and index.

A state draw must be fixed across its inner process replicates. State replicate zero preserves the R0-03 initial-state seed; process replicate zero-state preserves the R0-03 process seed. Additional state replicates and their inner process streams use separate deterministic namespaces. Changing the number of process replicates must not change a sampled initial state. Record the exact seed scheme, counts, and all input/configuration hashes.

## 4. Initial design and computational acceptance

A feasible initial diagnostic is:

- at least 50–100 outer initial-state draws;
- at least 20–50 inner event replicates per outer draw;
- fixed prototype counts during the outer/inner comparison;
- separate prototype-resolution sensitivity at 8, 16, 32, 64 and 128 prototypes;
- the same country/origin/target cells for all uncertainty designs.

These are initial diagnostic targets, not universal sample-size guarantees. Increase the number of outer and inner draws until means, variance components and forecast quantiles are numerically stable. Extreme 2.5% and 97.5% quantiles must not be reported as stable when the effective number of tail draws is too small.

## 5. Calibration and evaluation

For each source of uncertainty and for the total predictive distribution, report:

- variance component by country, forecast origin and horizon;
- MAE/RMSE/bias of the predictive centre;
- pinball loss at 2.5%, 10%, 50%, 90% and 97.5%;
- 80%/95% coverage and mean interval width;
- Winkler or weighted interval score (WIS), and CRPS where a full distribution is available;
- PIT or quantile reliability diagnostics;
- country-cluster uncertainty intervals;
- prototype-resolution sensitivity.

Intervals must be evaluated on untouched historical observations. Do not tune uncertainty multipliers on the final test cohort. If an interval is too narrow, first identify the missing uncertainty component or model misspecification; do not widen it with an arbitrary constant.

## 6. Demographic coherence checks

The nested model must preserve:

- integer, non-negative female population stocks by age;
- births and deaths that reconcile with the represented population;
- age transitions and cohort identities;
- parity transitions consistent with births;
- ASFR denominators measured in compatible female person-years;
- total births consistent with ASFR × female exposure;
- population balance after births, deaths and migration.

The current `1 - qx/2` person-year approximation assumes deaths uniformly distributed within the annual interval and omits migration. It is only a first-order approximation; a Lexis-consistent exposure and age-transition calculation remains required.

## 7. Promotion rule

R0-04 is complete only when:
1. the process and initial-state variance components are separately estimated;
2. parameter, prior, data, migration and structural uncertainty are addressed or explicitly bounded;
3. total predictive intervals are calibrated on untouched historical origins and country-held-out samples;
4. interval sharpness/proper scores improve without losing country coverage or point accuracy;
5. the full decomposition is reproducible from the model manifest and run artifacts.

Until then, current R0-03 process-only intervals are conditional diagnostic intervals, not total fertility forecast intervals.
