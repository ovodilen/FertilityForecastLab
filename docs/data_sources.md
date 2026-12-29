# Data sources, vintages and licensing

## UN World Population Prospects 2024

Official catalogue: https://population.un.org/wpp/downloads/  
Bulk-download manifest: https://population.un.org/wpp/assets/downloads.json

The pipeline downloads the following official CSV.GZ files from the manifest:

| Input | Official WPP file | Use |
|---|---|---|
| ASFR by single age | `WPP2024_Fertility_by_Age1.csv.gz` | Fertility schedule by maternal single age |
| Female exposure, 1950–2023 | `WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz` | Historical female person-years |
| Female exposure, 2024–2100 | `WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz` | Medium-variant exposures for scenario/context; not used as future input in historical backtests |
| Female life table, 1950–2023 | `WPP2024_Life_Table_Complete_Medium_Female_1950-2023.csv.gz` | Historical female `qx` |
| Female life table, 2024–2100 | `WPP2024_Life_Table_Complete_Medium_Female_2024-2100.csv.gz` | UN medium mortality scenario; not used beyond a historical forecast origin |

The UN catalogue describes ASFR as births to women of a particular single age divided by the number of women at that age. The published WPP file stores ASFR per 1,000 women; the preparation code divides by 1,000 to obtain births per woman-year. The age-specific fertility file also contains the percent age-specific rate and births. Population-exposure and life-table files have single-age data. WPP CSVs use UTF-8 and carry location/variant/year fields; see the catalogue's data dictionary.

**Important vintage rule:** the current full revision remains WPP2024 as of 29 December 2026. The UN's interim update dated 19 January 2026 corrected Togo population counts. The UN says Togo fertility and mortality rates were unchanged, other locations and global/regional aggregates were unchanged, and the next WPP revision is postponed from 2026 to **11 July 2027**. Record this update in a run manifest; do not silently substitute Togo's revised population counts into an unchanged exposure series.

License: CC BY 3.0 IGO. Suggested citation: United Nations, Department of Economic and Social Affairs, Population Division (2024). *World Population Prospects 2024, Online Edition*. Include the UN attribution and link to the licence when redistributing derived tables. Do not treat this project's MIT software licence as a licence for UN data.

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

The RFD territorial definition is Russia within borders as of 17 March 2014. Its youngest ASFR column (`age_15`) is the combined group 15 and younger; ages 16-49 are single-year groups.
Its `age_15` ASFR is the youngest "15 and younger" group; ages 16-49 are
single-year groups. The single-year estimates for 1956-1958 were interpolated
from five-year age groups. Birth-order rates in 1999-2010 include provider-
documented proportional imputation where registration data were incomplete.
The ABM's primary Russian schedule therefore uses all-birth ASFR rather than
birth-order components.

When `--russia-rfd-asfr` is passed to the ABM runner, only Russian fertility
is replaced by the HSE series. WPP2024 female exposure and mortality remain in
use. Because RFD and WPP have different territorial/source definitions, this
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

## BayesTFR

CRAN package: https://cran.r-project.org/package=bayesTFR  
Reference manual: https://cran.r-project.org/web/packages/bayesTFR/refman/bayesTFR.html

At assembly time (29 December 2026), CRAN reports `bayesTFR` **7.4-5**, published 30 July 2026. It implements the two-phase Bayesian hierarchical fertility model: Phase II for the fertility transition and Phase III for post-transition fertility, with posterior trajectories and uncertainty intervals. It supports annual or five-year intervals. Record the package version and MCMC diagnostics for every run. Do not call a result a UN forecast unless the input data, model version, scenario and other UN assumptions actually match the relevant WPP release.

## Optional covariates and individual-level survey sources

The article's agent attributes include education, income, housing, urban/rural residence, desired number of children and reproductive-behaviour type. National aggregates such as GDP per capita or urban share are not substitutes for individual-level covariates. v0.1 uses clearly labelled latent priors when no observed microdata are supplied. A future adapter may ingest licensed DHS/MICS/WVS microdata or published aggregates. Before doing so, document country-year coverage, survey weights, variable harmonization, access restrictions, confidentiality and representativeness.

## Source-vintage policy

For the primary comparison:

- empirical TFR targets are observed estimates only; exclude projection rows and do not score interpolated values as observations;
- each model's historical training inputs are cut at its forecast origin;
- the common target cohort is the intersection of country-year observations available for all three models;
- WPP future mortality/projection rows must not leak into historical backtests;
- report differences in source vintage explicitly, because ABM single-age inputs come from WPP while NeuralTFR/BayesTFR use the empirical TFR panel.

## Harmonized empirical TFR panel and BayesTFR input

The preparation step stores raw observed estimates separately and creates one annual country-year target using the median of multiple reports. For BayesTFR, annual medians are placed on a 1950-to-origin grid. Only gaps between two observed years are linearly interpolated; the leading and trailing unobserved segments remain blank. The `last.observed` field is the final actual empirical year for that country, not the global forecast origin. This follows the annual wide-input convention visible in the pinned NeuralTFR BayesTFR inputs.
