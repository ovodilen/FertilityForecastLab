> **Archived implementation note (2027-01-01):** this first pilot predates the R0-02 population-stock/exposure correction and is retained for audit only.

> **Historical baseline only — ABM v0.1 (superseded).**
>
> The report below used aggregate-population binomial birth draws before the representative-agent correction. Its ABM point-error and interval estimates are retained for reproducibility/audit, but must not be interpreted as results for ABM v0.2. The current v0.2 rerun is tracked at https://github.com/ovodilen/FertilityForecastLab/actions/runs/52399974797.

# First five-country historical pilot

**Reproducible result from WPP2024 + pinned NeuralTFR/BayesTFR forecast inputs.**  
Completed workflow: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52396905246  
ABM implementation commit: `8594f7c78d1b817c46a1fd45e50775fd8d0a791d`  
Pinned NeuralTFR source commit: `376fb7611a368f9e79d739a36612981cc35e77d7`

## Experimental design

- ABM diagnostic countries: CHN, IND, NGA, RUS, USA.
- Forecast origins: 1995, 2000, 2006.
- Forecast horizon: 15 years.
- ABM: 10 stochastic runs, 32 weighted representative female agents per age.
- Comparator methods: recorded upstream NeuralTFR forecasts and BayesTFR summaries.
- Common evaluation cohort: 225 identical country-origin-year cells, 5 countries.
- Outcomes: empirical observed TFR; multiple source estimates in one country-year are aggregated by the annual median.

This is a diagnostic pilot, not a global ranking. NeuralTFR and BayesTFR forecasts were imported from the pinned upstream research repository; they were not re-trained in this workflow.

## Main results on the identical 225-cell sample

Lower is better.

| Model | MAE | RMSE | sMAPE |
|---|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.0573% |
| ABM reconstruction | 0.2707 | 0.3506 | 13.3108% |
| BayesTFR | 0.2828 | 0.5010 | 8.7148% |

## Results by forecast origin

| Origin | Model | MAE | RMSE | sMAPE |
|---:|---|---:|---:|---:|
| 1995 | NeuralTFR | 0.1727 | 0.2438 | 6.7342% |
| 1995 | ABM reconstruction | 0.1822 | 0.2433 | 8.3311% |
| 1995 | BayesTFR | 0.2424 | 0.4228 | 7.6724% |
| 2000 | NeuralTFR | 0.2340 | 0.3994 | 8.0851% |
| 2000 | BayesTFR | 0.2943 | 0.5995 | 7.6743% |
| 2000 | ABM reconstruction | 0.3313 | 0.4247 | 18.6244% |
| 2006 | NeuralTFR | 0.2210 | 0.3056 | 9.3526% |
| 2006 | BayesTFR | 0.3117 | 0.4634 | 10.7976% |
| 2006 | ABM reconstruction | 0.2984 | 0.3593 | 12.9768% |

## Country-level MAE

| ISO3 | ABM | BayesTFR | NeuralTFR |
|---|---:|---:|---:|
| CHN | 0.219 | 0.080 | 0.090 |
| IND | 0.299 | 0.185 | 0.147 |
| NGA | 0.353 | 0.914 | 0.482 |
| RUS | 0.335 | 0.120 | 0.185 |
| USA | 0.147 | 0.115 | 0.142 |

## Paired statistical comparison

The bootstrap resamples countries, not individual years, to preserve within-country dependence. There are only five independent country clusters, so the results are exploratory.

- ABM minus NeuralTFR mean absolute error: +0.0615; 95% country-bootstrap interval [-0.0466, +0.1467]; raw Wilcoxon p=0.1875; Holm-adjusted p=0.5625.
- ABM minus BayesTFR mean absolute error: -0.0122; interval [-0.3025, +0.1644]; raw p=0.6250; Holm-adjusted p=1.0000.
- ABM has much worse 80% and 95% interval scores in this pilot. For ABM, empirical coverage of the nominal 80% interval was 8.0%, 4.0% and 2.7% at the three origins; 95% coverage was 9.3%, 5.3% and 2.7%.

No pairwise test establishes a significant ABM advantage. The point-error ranking favours NeuralTFR in this pilot; ABM is slightly below BayesTFR in pooled MAE but the difference is highly uncertain.

## Interpretation and limitations

1. **The current ABM is not at NeuralTFR parity.** It is an initial fertility-focused reconstruction, not the original authors' 193-country digital twin.
2. **The ABM prediction intervals are not calibrated.** Ten replicates describe only stochastic variation conditional on fixed priors and model structure. They omit parameter, data, migration and structural uncertainty. The severe under-coverage shows this limitation directly.
3. **Behavioural parameters remain priors.** Education, income, housing and reproductive-behaviour attributes have not yet been estimated from harmonized individual survey microdata.
4. **No partner formation or migration yet.** The current ABM omits male agents, couple formation, kinship networks and international migration.
5. **Current-vintage retrospective inputs.** Forecast values after each origin are excluded, but WPP2024 and the current empirical TFR panel are revised historical data. This is not a strict real-time-vintage backtest recreating exactly what a forecaster knew in 1995, 2000 or 2006.
6. **NeuralTFR's direct published horizon is 15 years.** It cannot be treated as an evaluated forecast to 2100.

## Next development priorities

1. Improve interval calibration by estimating uncertainty in latent priors and behavioural coefficients, not merely increasing the number of simulation runs.
2. Fit behaviour and family-formation parameters to survey microdata and validate them out-of-sample.
3. Add migration and male/partner agents.
4. Expand the common-cohort rolling-origin backtest to all countries with sufficient observed TFR history.
5. Run a separate 2023–2100 scenario comparison. Direct NeuralTFR results must stop at 2038; any recursive extension beyond this point must be labelled as extrapolation, not the published NeuralTFR forecast.

## Data provenance

The workflow artifact includes the processed WPP single-age panel, raw and annual-median empirical TFR tables, forecast files, run manifest and generated report. The artifact is retained in GitHub Actions for 30 days.

- WPP2024: https://population.un.org/wpp/
- WPP2024 19 January 2026 Togo update: https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- BayesTFR: https://cran.r-project.org/package=bayesTFR
- Agent-based model paper: https://doi.org/10.31857/S0869587323010048
