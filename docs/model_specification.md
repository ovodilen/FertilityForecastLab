## 2. Fertility-focused reconstruction — compressed person-state transition

The ABM uses a **compressed person-state microsimulation**. It does not allocate one Python object per real woman. Instead, it samples a finite set of latent-state prototypes for each single age and stores the exact integer number of women assigned to each prototype state. Birth and survival events are then drawn over those represented people, not over the number of prototypes.

Each row in the compressed state table carries:

- age and parity (number of existing children);
- desired number of children;
- education and income categories;
- housing indicator;
- urban/rural indicator;
- reproductive-behaviour category;
- `agent_count`: the integer number of real women in this compressed state group;
- `unit_weight`: fixed at 1 person per counted woman;
- `weight = agent_count × unit_weight`: the represented female population, equal to `agent_count`.

Initially, each single age receives `agents_per_age` sampled latent-state prototypes. The WPP female population stock for that age is converted to an integer number of people and allocated as evenly as possible across those prototypes, preserving the age-specific stock exactly to the nearest person. The stock comes from `WPP2024_PopulationBySingleAgeSex` (the WPP mid-period population measure) and is distinct from the `WPP2024_PopulationExposureBySingleAgeSex` person-year denominator. Across each annual transition between WPP reference dates, ABM approximates person-year exposure as the reference-date stock at the start of the transition multiplied by `1 - qx/2`, assuming deaths are uniformly distributed within the year. Migration and other within-year stock changes are not represented in this exposure approximation. Before simulation, the ABM rejects missing/non-finite or negative population stocks, duplicate age rows and ages outside the supported integer range 0–100; missing population is never silently treated as zero. The synthetic attributes are drawn from explicit priors in `configs/abm_priors.json`. These priors are software starting assumptions, not observed microdata or parameter estimates from Makarov et al.

Rows are compressed only when their simulated state agrees. Since all people have unit expansion weight, rows with identical states can be merged by summing their integer person counts. `agents_per_age` controls the resolution of the sampled latent-state distribution; it no longer controls the number of women exposed to stochastic birth/death events.

For each maternal age `a` at the forecast origin, an age-specific intercept `alpha[a, origin]` is calibrated by bisection so the weighted mean birth-event probability matches the ASFR multiplied by the expected fraction of a year lived, `1 - qx[a]/2`. Future event probabilities use the same conversion with the forecast-year `qx`; simulated births divided by the corresponding estimated person-years therefore produce an ASFR on a person-year basis. The future age intercept evolves using an exponentially damped extrapolation of the historical log-ASFR trend:

`log f[a,t+h] = log f[a,t] + b[a] * tau * (1 - exp(-h/tau))`

where `b[a]` is the OLS slope in the recent observed log-ASFR series and `tau` is the trend half-life. This is a declared modelling choice, not a formula reported by Makarov et al.

### Annual transitions

1. **Fertility calibration.** The WPP single-age ASFR age profile is scaled so its age sum matches the annual-median empirical TFR through the forecast origin. No observed TFR after the origin is used in a historical backtest.
2. **Birth events.** For each row aged 15–49, the number of births is drawn from `Binomial(agent_count, p)`, where `agent_count` is the integer number of real women in that compressed state group. This is equivalent to independent Bernoulli birth events for the represented women when they share the row's state-specific probability. No event count is multiplied by an expansion weight.
3. **Parity.** Women in the birth count transition to the next parity state; non-births retain their parity. The group is split by the two integer event counts and then compressed with other identical states.
4. **Newborns.** The number of female newborns is sampled from the birth count using `female_birth_share = 0.4878`. Newborn girls inherit their mother's group-level latent attributes and enter the next annual census at age one after the first half-year survival approximation.
5. **Mortality.** Survival is sampled from `Binomial(agent_count, 1 - qx)` over all represented women at each age. Historical backtests hold mortality at the forecast-origin schedule. The long-run scenario can supply WPP2024 Medium future `qx` schedules explicitly.
6. **Aggregation.** Annual ASFR is represented births at maternal age `a` divided by estimated female person-years at age `a`; annual TFR is the sum of ASFR across ages 15–49. The person-year denominator is an internal midpoint-mortality approximation from the beginning-of-step WPP stock, not an externally observed exposure series.

The latent-state population is initialized once per country and forecast origin from a dedicated deterministic seed derived from base seed, ISO3 and origin (BLAKE2b). The same sampled state groups are reused across event replicates. Each event replicate has its own independent seed derived from base seed, ISO3, origin and replicate index. This separates initial prototype sampling from birth/death process variation and makes replicate-count diagnostics interpretable. The stochastic event layer samples over represented person counts; `agents_per_age` controls the latent-state prototype resolution, not the number of event trials.

The reported ABM intervals are quantiles across event replicates **conditional on the fixed sampled latent-state population**, behavioural priors and model structure. The prototype-resolution experiment is implemented in `scripts/run_abm_prototype_sensitivity.py` and automated by `.github/workflows/abm-prototype-sensitivity.yml`; it compares 8, 16, 32, 64 and 128 prototypes on an exact common observed cohort. This is a numerical-resolution diagnostic, not a way to tune on the final test sample. They do not include uncertainty in initial latent-state composition, behavioural coefficients, data vintages, migration or model structure. Increasing the number of event replicates improves Monte Carlo stability but does not cover those omitted sources of uncertainty; prototype-resolution sensitivity and parameter/prior uncertainty must be reported separately.

## 2.1 Russian fertility schedule override

When the `--russia-rfd-asfr` option is supplied to an ABM runner, ISO3 `RUS`
uses the HSE Russian Fertility Database (RFD) all-birth age-specific fertility
schedule instead of the WPP ASFR scaled to the project's external empirical TFR.
The source is available for 1946-2023. The selected schedule is clipped at the
forecast origin, so historical backtests do not read future HSE observations.

The imported rates are births per woman-year. The sum of the 15-49 rates
reproduces the HSE period TFR up to source rounding (maximum absolute
difference in the 1946-2023 check: 0.000491). The youngest HSE column
`age_15` is the provider's 15-and-younger group; it is not a fully isolated
single age 15. Ages 16-49 are single-year groups. This definition is preserved
rather than silently relabelled as a pure age-15 rate.

The Russian fertility schedule therefore has a different territorial/source
definition from WPP2024: HSE RFD describes Russia in borders as of 17 March 2014.
The ABM takes female population stocks and mortality qx from WPP2024; it estimates person-year exposure internally from the stock and annual qx.
This is a deliberate hybrid input, not a fully harmonized territorial cohort.
The resulting source label is `hse_rfd_asfr_all_births`.

HSE RFD's birth-order breakdowns are retained in a separate period-indicator
table, but they are not used in the primary ABM schedule because the provider
documents proportional imputation in parts of 1999-2010. The ABM uses all-birth
ASFR for the primary schedule.

## 3. Which parameters are estimates and which are priors?

The WPP ASFR, female population stocks and female person-year exposure series are published UN inputs. The ABM uses population stocks to initialize agents and its own mortality-adjusted approximation for simulated future person-years. The recent trend slopes are estimated from data available on or before the forecast origin. The ABM regression coefficients and latent-agent distributions in `configs/abm_priors.json` are **explicit starting priors**, not empirically estimated effects and not values from the original article.

The default priors are for software smoke tests and sensitivity analysis. Before a substantive behavioural forecast is claimed, they need calibration against harmonized individual-level survey data (for example DHS/MICS/WVS, subject to each source's licence and access conditions) and validation on held-out populations/periods. Do not interpret the coefficient signs as causal effects.

## 4. What is not yet implemented

- a male-agent / couple-formation layer;
- country-agent macroeconomic state equations;
- explicit kinship graphs and geographical social networks;
- age-/sex-selective international migration;
- endogenous country-specific urbanization, labour-market, education and housing transitions;
- full reproduction of the paper's regionalization and de-urbanization scenario definitions;
- exact author model calibration or original supercomputer code.

These are material scientific limitations. The model should be described as a fertility-focused agent-based reconstruction, not as the original 193-country digital twin.
