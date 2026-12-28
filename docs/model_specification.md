# Model specification and mapping to the 2023 article

## 1. What the paper actually specifies

Makarov et al. (2023), pp. 30–32 (journal pagination), describe a global demographic agent-based model for 193 UN member states. An individual agent has sex, age, country, urban/rural settlement, number of children, desired number of children, reproductive-behaviour type, family links, housing provision, education and income. Country agents hold GDP, GDP per capita, average income, population, urban/rural population, age-sex structure, labour-market measures, urban/rural TFR, life expectancy and mortality indicators.

The annual model cycle includes:

1. loading country/demographic input data;
2. constructing a synthetic society whose distributions match observed demographic structures;
3. instantiating agents and relationships;
4. removing deaths according to age/sex/country/settlement-specific mortality;
5. selecting fertile women who wish to have a child;
6. creating newborn agents and assigning inherited attributes/family links;
7. simulating international migration;
8. aggregating statistics and updating collections.

The paper also says stochastic experiments should be repeated and averaged (20 runs are reported for the scenarios). It presents three main scenarios: inertial baseline, regionalization with reduced migration and de-urbanization with changing settlement structure/reproductive strategies.

**The paper does not publish** the full fertility-decision equation, parameter estimates, the initial micro-population, or the authors' simulator source code. Therefore this repository implements a transparent reconstruction, not the original digital twin.

## 2. Implemented fertility-focused reconstruction (v0.1)

The unit of simulation is a weighted representative female agent group. Each row represents women of one exact age and a combination of latent characteristics:

- parity (number of existing children);
- desired number of children;
- education category;
- income category;
- housing indicator;
- urban/rural indicator;
- reproductive-behaviour category;
- survey/population expansion weight.

The synthetic attributes are drawn from explicit priors in `configs/abm_priors.json`. These are software priors for initial experiments, not observed microdata or parameters from Makarov et al.

For each maternal age `a` at forecast origin, an age-specific intercept `alpha[a, origin]` is calibrated by bisection so the weighted mean probability for women of age `a` reproduces the observed WPP ASFR for that age. The future age intercept evolves using an exponentially damped extrapolation of the historical log-ASFR trend:

`log f[a,t+h] = log f[a,t] + b[a] * tau * (1 - exp(-h/tau))`

where `b[a]` is the OLS slope in the recent observed log-ASFR series and `tau` is the trend half-life. This is a declared modelling choice, not a formula reported by Makarov et al.

### Annual transitions

- For each female agent group aged 15–49, births are drawn from a weighted binomial distribution using `p(i,a,t)`.
- Mothers who give birth move to the next parity state; non-birth groups retain parity.
- Female newborns are added as age-zero agents with a female birth share of 0.4878 (sex ratio approximately 105 male births per 100 female births).
- The population is aged by one year and weighted by survival `1 - qx`.
- For a historical backtest, mortality `qx` is held at the **forecast-origin schedule**. No mortality observation after the origin is used.
- Migration is not simulated in v0.1. The published paper includes it, but a credible implementation needs age-, sex- and preferably fertility-selective migration flows, not a single net migration total.

The annual ASFR is computed as simulated births at age `a` divided by female person-years at risk at age `a`; the annual TFR is the sum of ASFR across ages 15–49.

## 3. Which parameters are estimates and which are priors?

The WPP ASFR levels and female exposure distributions are observed/modelled input series published by the UN. The recent trend slopes are estimated from data available on or before the forecast origin. The ABM regression coefficients and latent-agent distributions in `configs/abm_priors.json` are **explicit starting priors**, not empirically estimated effects and not values from the original article.

The default priors are for software smoke tests and sensitivity analysis. Before a substantive result is described as a behavioural forecast, they need calibration against harmonized individual-level survey data (for example DHS/MICS/WVS, subject to each source's licence and access conditions) and validation on held-out populations/periods. Do not interpret the coefficient signs as causal effects.

## 4. What is not yet implemented

- a male-agent / couple-formation layer;
- country-agent macroeconomic state equations;
- explicit kinship graphs and geographical social networks;
- age-/sex-selective international migration;
- endogenous country-specific urbanization, labour-market, education and housing transitions;
- full reproduction of the paper's regionalization and de-urbanization scenario definitions;
- exact author model calibration or original supercomputer code.

These are material scientific limitations. The model should be described as a fertility-focused agent-based reconstruction, not as the original 193-country digital twin.
