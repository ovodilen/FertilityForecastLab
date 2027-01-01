# Data sources, vintages and licensing

## UN World Population Prospects 2024

Official catalogue: https://population.un.org/wpp/downloads/  
Bulk-download manifest: https://population.un.org/wpp/assets/downloads.json

The pipeline downloads the following official CSV.GZ files from the manifest:

| Input | Official WPP file | Use |
|---|---|---|
| ASFR by single age | `WPP2024_Fertility_by_Age1.csv.gz` | Fertility schedule by maternal single age |
| Female population stock, 1950–2023 | `WPP2024_PopulationBySingleAgeSex_Medium_1950-2023.csv.gz` | Point-in-time female stock by single age; initializes ABM agents |
| Female population stock, 2024–2100 | `WPP2024_PopulationBySingleAgeSex_Medium_2024-2100.csv.gz` | Medium-variant stock context; not used as future ABM population input after its origin |
| Female exposure, 1950–2023 | `WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz` | Historical female person-years |
| Female exposure, 2024–2100 | `WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz` | Medium-variant exposures for scenario/context; not used as future input in historical backtests |
| Female life table, 1950–2023 | `WPP2024_Life_Table_Complete_Medium_Female_1950-2023.csv.gz` | Historical female `qx` |
| Female life table, 2024–2100 | `WPP2024_Life_Table_Complete_Medium_Female_2024-2100.csv.gz` | UN medium mortality scenario; not used beyond a historical forecast origin |

The UN catalogue describes ASFR as births to women of a particular single age divided by the number of women at that age. The published WPP file stores ASFR per 1,000 women; the preparation code divides by 1,000 to obtain births per woman-year. The age-specific fertility file also contains the percent age-specific rate and births. Population-exposure and life-table files have single-age data. WPP CSVs use UTF-8 and carry location/variant/year fields; see the catalogue's data dictionary.

**Important vintage rule:** the current full revision remains WPP2024 as of 29 December 2026. The UN's interim update dated 19 January 2026 corrected Togo population counts. The UN says Togo fertility and mortality rates were unchanged, other locations and global/regional aggregates were unchanged, and the next WPP revision is postponed from 2026 to **11 July 2027**. Record this update in a run manifest; do not silently substitute Togo's revised population counts into an unchanged exposure series.

License: CC BY 3.0 IGO. Suggested citation: United Nations, Department of Economic and Social Affairs, Population Division (2024). *World Population Prospects 2024, Online Edition*. Include the UN attribution and link to the licence when redistributing derived tables. Do not treat this project's MIT software licence as a licence for UN data.

## Human Fertility Database — local age-parity inputs

The ABM can optionally initialize women by age-specific parity from registered HFD input files `XXXparity.txt`. The importer and accepted-row contract are documented in [HFD parity initialization](hfd_parity_initialization.md).

Official references: [data availability](https://www.humanfertility.org/Data/Availability), [zipped data files](https://www.humanfertility.org/Data/ZippedDataFiles), [user agreement](https://www.humanfertility.org/Data/UserAgreement), [file formats](https://www.humanfertility.org/File/GetDocumentFree/Docs/formats.pdf), and [methodological protocol](https://www.humanfertility.org/File/GetDocument/Docs/methods.pdf).

HFD input records are not treated as CC BY HFD constructed outputs: their distribution terms inherit the original provider restrictions. Do not commit raw input files or derived parity distributions, do not upload them to public Actions artifacts, and verify provider permission for any external/commercial use. The importer writes to git-ignored `data/local/hfd/` and stores source hashes/metadata only in local manifests.

Only 1 January point-in-time counts with one-year age groups 15–49, age-classified (not cohort) observations, `Access=O`, `LDB=1`, known parity categories and an age-specific `Parity=TOT` control are eligible. Exposure rows (date fields "."), unknown/confidential parity mass and mismatched totals fail closed. The production importer defaults to same-calendar-year snapshots for each forecast origin; it does not silently carry forward a stale census distribution. Open-ended top parity is collapsed to the ABM `max_parity` and recorded as an assumption. If no valid local HFD distribution exists for a country/origin, the ABM explicitly records the existing Poisson cohort fallback.

HFD parity is an optional partial-coverage source, not a global replacement for WPP or a complete 237-area parity panel. The HFD January 1 population structure is applied as shares to the WPP same-year mid-period female stock, which is an approximation; age/territorial harmonization and top-code sensitivity remain research tasks.

## Russian Fertility Database (HSE University)

Source: <https://demogr.hse.ru/RFD/>. The project downloads the openly licensed
period workbooks with `scripts/download_rfd.py` and normalizes the all-birth
ASFR and period indicators with `scripts/import_rfd_workbooks.py`.

Tracked normalized files:
- `data/processed/russia_hse_rfd_asfr.csv.xz`: annual all-birth ASFR for ages
  15-49, 1946-2023, births per woman-year.
- `data/processed/russia_hse_rfd_period.csv.xz`: period TFR by birth order and
  mean age at birth, 1946-2023.

The RFD is licensed CC BY 4.0. Attribute the International Laboratory for
Population and Health, HSE University, and cite Churilova et al. (2024),
*Population and Economics*, 8(4), 138-149,
<https://doi.org/10.3897/popecon.8.e135073>.

The RFD territorial definition is Russia within borders as of 17 March 2014.
Its youngest ASFR field (`age_15`) is the combined 15-and-younger group; ages
16-49 are single-year groups. The single-year estimates for 1956-1958 were
interpolated from five-year age groups. Birth-order rates in 1999-2010 include
provider-documented proportional imputation where registration data were
incomplete. The ABM's primary Russian schedule therefore uses all-birth ASFR
rather than birth-order components.

When `--russia-rfd-asfr` is passed to the ABM runner, only Russian fertility
is replaced by the HSE series. WPP2024 female population stocks at the origin
and mortality remain in use; simulated annual person-years are estimated
separately from stock and age-specific `qx`. Because RFD and WPP have different territorial/source definitions, this
hybrid must be identified explicitly in reports. NeuralTFR, BayesTFR and all
non-Russian ABM inputs are unchanged.

## Russian Fertility and Mortality Database (NES)

Source: <https://www.nes.ru/research-main/research-centers/demogr/demogr-fermort-data>.
The NES database is a useful historical comparator for Russian fertility and
age-/sex-specific mortality, including regional series. The published user
agreement prohibits publication of the data in whole or part and transfer to
other users. Accordingly, no raw NES observations are committed or placed in
public workflow artifacts. WPP2024 remains the public, reproducible mortality
input for ABM until a current, redistributable Russian age-specific mortality
series with compatible coverage and licence is available. See
`docs/russia_data_sources.md` for coverage and licensing detail.

## NeuralTFR data and code

Upstream repository: https://github.com/FaMori/NeuralTFR  
Pinned reference commit inspected for this project: `376fb7611a368f9e79d739a36612981cc35e77d7` (22 October 2026).

Its README reports a recurrent GRU encoder-decoder trained on 12-year histories to forecast TFR 15 years ahead, with predictive quantiles 2.5%, 10%, 50%, 90% and 97.5%, across 230 countries and territories. The raw panel combines the UN empirical TFR compilation with additional national-office/Eurostat/ECLAC sources. Its repository includes recorded forecasts and models for historical origins 1995, 2000 and 2006 and a 2023 projection.

The upstream source is Apache-2.0, but its underlying external data retain their providers' terms. The project therefore clones/pins upstream code and data rather than copying and relicensing them.

## Pooled spline quantile regression

The NeuralTFR paper also evaluates a pooled spline quantile-regression baseline. Its reference implementation is `baselines/regression.py` in the same pinned upstream repository; its recorded historical and 2023 forecast outputs are stored under `results/baselines/spline/`. The predictors are the current TFR level and the three most recent annual changes, with shared coefficients across countries, spline hinges at predictor deciles, non-crossing 2.5/10/50/90/97.5% quantiles, and a second-difference penalty across forecast years. For the historical backtest and the direct origin-2023 scenario, FertilityForecastLab imports the authors’ recorded Parquet forecasts rather than re-fitting the model; this published direct horizon ends in 2038. Separately, the NeuralTFR refresh workflow uses the same pinned author implementation to fit an origin-2025 spline model on exactly the refreshed panel used by NeuralTFR-2025. That forecast ends in 2040; its coefficient file, source/panel hashes and forecast summary are retained as model artifacts. Neither spline forecast is extrapolated to 2100. Article: Ciganda et al. (2026), https://arxiv.org/abs/2605.23858.

## BayesTFR

CRAN package: https://cran.r-project.org/package=bayesTFR  
Reference manual: https://cran.r-project.org/web/packages/bayesTFR/refman/bayesTFR.html

At assembly time (29 December 2026), CRAN reports `bayesTFR` **7.4-5**, published 30 July 2026. It implements the two-phase Bayesian hierarchical fertility model: Phase II for the fertility transition and Phase III for post-transition fertility, with posterior trajectories and uncertainty intervals. It supports annual or five-year intervals. Record the package version and MCMC diagnostics for every run. Do not call a result a UN forecast unless the input data, model version, scenario and other UN assumptions actually match the relevant WPP release.

## IHME Global Burden of Disease 2021 fertility forecasts

Study: Bhattacharjee et al. / GBD 2021 Fertility and Forecasting Collaborators (2024), *Global fertility in 204 countries and territories, 1950–2021, with forecasts to 2100*, The Lancet 403, 2057–2099. DOI: <https://doi.org/10.1016/S0140-6736(24)00550-6>. Study record and full text: <https://pmc.ncbi.nlm.nih.gov/articles/PMC11122687/>. IHME GHDx source record: <https://ghdx.healthdata.org/record/ihme-data/global-burden-disease-study-2021-gbd-2021-fertility-1950-2100>.

The project reads the file `data/raw/gbd2021/GBD_1950_2100_TFR.CSV` from the external NeuralTFR checkout pinned at `376fb7611a368f9e79d739a36612981cc35e77d7`. The file is not copied into FertilityForecastLab. It contains location/year TFR rows, scenario identifiers, central values (`val`) and uncertainty bounds (`lower`, `upper`). The adapter selects only `measure_name=Total Fertility Rate`, `metric_name=Rate`, and `scenario_name=Reference`, then imports forecast years 2022–2100 with forecast origin **2021**. Historical GBD estimates through 2021 are not imported as historical backtest forecasts.

The main comparison uses the GBD Reference scenario only. Other GBD scenarios are not pooled with Reference and would have to be reported as separate sensitivity scenarios. GBD supplies 95% uncertainty intervals; the adapter maps `lower` and `upper` to the 2.5% and 97.5% columns and leaves the 10%/90% quantiles empty. It does not derive an 80% interval from the 95% interval.

GBD and WPP territory labels are not fully identical. The adapter maps all 204 GBD country/territory forecast locations to WPP ISO3 areas by normalized location name and explicit location-name overrides (the six aliases in pinned upstream NeuralTFR plus five additional names for DPRK, Sri Lanka, Palestine, Sudan and Tanzania). It fails the import if fewer than 204 country/territory locations map; regional aggregates are excluded. Only successfully matched WPP areas enter the common cohort. This name reconciliation is an integration step, not a claim that IHME and WPP use identical boundary definitions.

**Origin/vintage caveat:** the GBD forecast originates in 2021, while the project's ABM, BayesTFR, NeuralTFR and PooledSplineQR direct scenario files originate in 2023. The five-method comparison for 2024–2038 is aligned by calendar year and common countries but is not a same-origin comparison. From 2039 onward NeuralTFR and PooledSplineQR are outside their published direct horizons; only ABM, BayesTFR and GBD are compared.

### IHME terms and redistribution

IHME data are subject to the IHME user agreement, not a permissive open-data licence. The current non-commercial terms permit use and publication of analysis results with attribution but prohibit redistribution/hosting of the underlying data set or country-year data for third-party download. The workflow therefore reads the source in its ephemeral pinned checkout, does not commit the GBD file or country-year forecast rows, and does not upload those rows as a GitHub Actions artifact. IHME-derived public report content and artifacts contain aggregate cross-country comparison results only; country-year IHME forecast rows are not published. Other methods' own output files may be included separately. Do not use the data commercially or imply IHME endorsement without the appropriate separate permission.

Use the required attribution: **“Source: Institute for Health Metrics and Evaluation. Used with permission. All rights reserved.”**

## Optional covariates and individual-level survey sources

The article's agent attributes include education, income, housing, urban/rural residence, desired number of children and reproductive-behaviour type. National aggregates such as GDP per capita or urban share are not substitutes for individual-level covariates. v0.1 uses clearly labelled latent priors when no observed microdata are supplied. A future adapter may ingest licensed DHS/MICS/WVS microdata or published aggregates. Before doing so, document country-year coverage, survey weights, variable harmonization, access restrictions, confidentiality and representativeness.

## Source-vintage policy

For the primary comparison:

- empirical TFR targets are observed estimates only; exclude projection rows and do not score interpolated values as observations;
- each model's historical training inputs are cut at its forecast origin;
- the common target cohort is the intersection of country-year observations available for all models being compared;
- IHME GBD 2021 is excluded from historical origins 1995/2000/2006 because its published estimates/forecast use information through 2021; using them at those earlier origins would introduce look-ahead bias. GBD is used only as its published Reference forecast from origin 2021;
- WPP future mortality/projection rows must not leak into historical backtests;
- report differences in source vintage explicitly, because ABM single-age inputs come from WPP while NeuralTFR/BayesTFR use the empirical TFR panel.

## Harmonized empirical TFR panel and BayesTFR input

The preparation step stores raw observed estimates separately and creates one annual country-year target using the median of multiple reports. For BayesTFR, annual medians are placed on a 1950-to-origin grid. Only gaps between two observed years are linearly interpolated; the leading and trailing unobserved segments remain blank. The `last.observed` field is the final actual empirical year for that country, not the global forecast origin. This follows the annual wide-input convention visible in the pinned NeuralTFR BayesTFR inputs.
