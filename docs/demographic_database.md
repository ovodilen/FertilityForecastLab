# Global demographic and social database

## Purpose

This database is the source-aware training store for FertilityFusionNet (FFN). It is designed to explain and forecast fertility, not merely to hold TFR values. The first intake combines annual UN WPP2024 demographic data, single-age population/death/exposure schedules, the project's empirical TFR panel, and selected annual World Bank indicators.

The source inventory lives in configs/demographic_source_catalog.json. It includes additional global sources that are not yet automatically ingested. A source is not considered integrated merely because it appears in the catalogue.

## First implemented intake

### UN World Population Prospects 2024

The builder downloads through the official UN download manifest:

- demographic indicators, Medium variant, 1950-2100;
- population by single age and sex, 1950-2023 and 2024-2100;
- deaths by single age and sex, 1950-2023 and 2024-2100;
- population exposure by single age and sex, 1950-2023 and 2024-2100;
- indicator notes and the 19 January 2026 Togo update archive.

The normalized project ASFR panel is also ingested. Single-age population, deaths, exposure and ASFR are stored in a compact wide table with one row per area/year/age and separate male, female and both-sex columns. Population and deaths are converted from thousands to persons; exposure is converted to person-years. Age-specific death rates are derived by dividing deaths by matching exposure and multiplying by 1,000. The wide representation preserves sex disaggregation without tripling the number of demographic rows.

The annual demographic-indicator table preserves its published units and all numeric indicator columns, with indicator names/units taken from the WPP notes file where available. It includes total births, total deaths, crude birth/death rates, population, TFR, life expectancy, growth and other published fields.

WPP years through 2023 are tagged model_estimate; 2024 onward is tagged projection. Do not describe the historical estimates as raw observed vital registrations. The builder applies the January 2026 Togo demographic-indicator and single-age population-exposure updates when those exact update files are present in the official archive. The update does not turn the entire WPP2024 vintage into a new WPP revision.

WPP source: https://population.un.org/wpp/  
Licence: CC BY 3.0 IGO. Required attribution: United Nations, Department of Economic and Social Affairs, Population Division (2024), *World Population Prospects 2024, Online Edition*.

### World Development Indicators

The first intake queries a curated list of 31 indicator codes through the World Bank Indicators API v2, for 1960-2026. Categories include:

- population growth and urban/rural structure;
- crude births/deaths, total fertility, adolescent fertility and mortality;
- age-structure shares;
- female labour-force participation and unemployment;
- female secondary/tertiary enrolment and adult literacy;
- family-planning demand satisfied by modern methods;
- GDP per capita, GDP growth, inflation, poverty and inequality;
- health expenditure, physician supply and skilled birth attendance.

The complete set is defined by WDI_INDICATORS in src/fertility_lab/demographic_database.py. Indicator coverage is sparse and differs substantially by country. Missing values remain missing; they are not filled with zero or silently interpolated. Codes returning 404 are recorded as unavailable in the source manifest; other API failures fail the build.

World Bank API documentation: https://datahelpdesk.worldbank.org/knowledgebase/articles/889392  
WDI portal: https://datatopics.worldbank.org/world-development-indicators/  
Attribution and licence terms must be retained for derived outputs; verify the terms for each source series.

### Existing empirical TFR panel

The existing annual empirical TFR panel is imported as the target table. Rows marked is_observed=False are excluded. The value is the project's existing annual-median convention; source labels are preserved in source_note. This does not imply that every original source observation is an official vital-statistics record.

## Database tables

The DuckDB database contains:

| Table / view | Grain | Purpose |
|---|---|---|
| observations | location ID / ISO3 × year × indicator | Long-form annual WPP indicators, WDI features and empirical TFR labels |
| indicator_catalog | indicator | Name, unit, category, source and feature role |
| source_catalog | source | Access, licence, URL and intake status |
| source_manifest | source asset / indicator request | URL, hash, byte size or row count, retrieval time and status |
| geo_dimension | WPP location ID × ISO3 | Harmonized WPP location key and display name; WDI-only records may have no WPP ID |
| age_demography | WPP location ID × ISO3 × year × single age | Compact wide male/female/both population, deaths, exposure, mortality rates and female ASFR | 
| age_pyramid | WPP location ID × ISO3 × year × age group | Five-year age bands plus 100+, male/female/both counts and within-sex shares |
| cohort_population | WPP location ID × ISO3 × birth cohort × year | Male/female/both population tracked along Lexis-diagram cohort diagonals |
| historical_predictors | source observation | Historical inputs marked as direct predictors |
| historical_lagged_inputs | source observation | Fertility target proxies and age-specific fertility components that require lags |
| target_tfr | area × year | Empirical annual TFR target observations |

The canonical long-form observation columns are:

iso3, loc_id, geo_name, year, age, sex, birth_cohort, age_group, indicator_code, value, unit, category, source_id, source_release, observation_status, is_projection, feature_role, source_note.

The age_demography table has one row per WPP location ID/ISO3, year and single age, with population_male/female/both, deaths_male/female/both, exposure_male/female/both, age-specific death_rate_per_1000_person_years_male/female/both, female_qx (female probability of death from the WPP life table), asfr_female, and births_age_female (ASFR multiplied by female person-year exposure). The derived age-specific births are model-estimate counts, not raw registered births. The table also stores birth_cohort, units, source and projection metadata. Population and death counts are persons; exposures are person-years; age-specific births are estimated births.

The age_pyramid table aggregates 0-4, 5-9, ... 95-99 and 100+ age groups. It stores counts and within-sex shares in separate male, female and both columns. The cohort_population table records each approximate birth cohort in every calendar year by male/female/both population. Both aggregate tables carry the projection/model-estimate flag so WPP scenarios cannot be mistaken for historical estimates. For single-age rows, birth_cohort is approximated as year - age; this is an annual mid-year alignment, not an exact birth date.

## Feature leakage and observation semantics

The data layer intentionally separates three concepts:

1. **Target:** empirical TFR observations used as labels.
2. **Direct predictor:** demographic/social history that can be used after the training pipeline applies the forecast-origin cutoff.
3. **Target proxy/component:** TFR, crude birth rate, ASFR and other fertility-related quantities. These remain available, but a model must shift them to an earlier year before use as predictors.

WPP 2024 projections from 2024 onward are marked is_projection=True, assigned feature_role=scenario_only, and excluded from the historical views. They must not be used as if they were observed future predictors. Historical WPP values are model estimates from a revised data vintage; they may embody information gathered after a historical forecast origin. The present database therefore supports origin-cut pseudo-real-time tests, not a fully archived real-time-vintage benchmark. That limitation must be stated in every result until historical vintage snapshots are available.

World Bank values are stored as published with their indicator code and API release context. WDI contains both reported and modelled/estimated indicators; series metadata and footnotes need to be reviewed before assigning high-confidence status. No missing value is interpreted as zero.

## Additional sources in the inventory

The catalogue records WHO GHO, UNICEF SDMX, UNESCO UIS, ILOSTAT, UN family-planning datasets, UNDP HDR, OECD Family Database, WIID, Eurostat, IPUMS International, DHS, HFD/HFC and the Russian HSE/NES databases.

Their inclusion in the source inventory does not imply that their records have been downloaded. Each next adapter must be accompanied by:
- a verified download/API contract and data dictionary;
- country/territory and time coverage audit;
- original unit and age/sex definitions;
- source and release provenance;
- an explicit licence/terms check;
- tests for duplicate rows, missingness, country mapping and revisions.

HFD/HFC and survey microdata may have redistribution restrictions. IPUMS and DHS require controlled extracts/registration. NES Russian observations must remain local under the provider agreement and must not enter public GitHub files or public Actions artifacts.

## Build and retrieve

Install dependencies and run locally:

~~~bash
python -m pip install -e ".[dev]"
python scripts/build_demographic_database.py \
  --start-year 1960 \
  --end-year 2026
~~~

Default outputs:

- data/database/fertility_demography.duckdb
- data/database/fertility_demography.manifest.json

The build also caches raw public WPP inputs in data/raw/demographic_database/; that directory is git-ignored. The monthly Build demographic database workflow runs the same command and uploads the database and manifests as a 90-day Actions artifact. The database is intentionally not committed as a binary file to Git.

Example SQL:

~~~sql
SELECT loc_id, iso3, year, age_group, population_female, share_female,
       population_male, share_male, population_both, share_both
FROM age_pyramid
WHERE iso3 = 'RUS' AND year BETWEEN 1990 AND 2023
ORDER BY year, age_group_start;

SELECT loc_id, iso3, year, age, population_female, deaths_female,
       exposure_female, death_rate_per_1000_person_years_female,
       asfr_female, birth_cohort
FROM age_demography
WHERE iso3 = 'RUS' AND year BETWEEN 1990 AND 2023
ORDER BY year, age;

SELECT iso3, year, value AS tfr
FROM target_tfr
WHERE iso3 = 'RUS'
ORDER BY year;

SELECT indicator_code, COUNT(*) AS n, MIN(year), MAX(year)
FROM observations
GROUP BY indicator_code
ORDER BY indicator_code;
~~~

## Current limitations and next intake priorities

The first version is a defensible foundation, not a claim that every global social dataset has already been ingested. It currently does not yet include all cause-specific mortality, marriage/divorce, parity progression, ideal family size, fertility intentions, birth order, household-level income, housing costs, childcare availability, parental-leave policy, or detailed regional/subnational series.

The next highest-value integrations are:
1. HFD/HFC age-specific and cohort fertility with order-of-birth and mean-age measures, under their data terms;
2. WHO/UNICEF maternal, infant and child health indicators;
3. UNESCO/ILOSTAT female education and labour histories;
4. UN family-planning prevalence and unmet need;
5. national monthly birth counts and female exposure, for near-real-time nowcasting (not direct annual TFR labels);
6. OECD family policy, WIID inequality, and local IPUMS/DHS survey aggregates.

Do not add an indicator to FFN merely because it is available. It should have a plausible demographic relationship, adequate country/time coverage, a stable definition, and no leakage from the future target.


## First successful full build — 30 December 2026

The feature-branch build completed successfully on GitHub Actions run 52727473763 (commit 50db9e8f). All required tables were created and validated. The resulting 197.6 MB artifact fertility-demography-db-11 (ID 18231555659) is retained until 30 March 2027.

| Measure | Rows / distinct values |
|---|---:|
| Long-form observations | 2,291,459 |
| Distinct ISO3 codes across combined sources | 282 |
| Indicator codes represented in observations | 87 |
| Single-age demographic rows | 3,614,487 |
| Five-year age-pyramid rows | 751,527 |
| Birth-cohort population rows | 3,614,487 |
| WPP annual observations | 1,926,374 |
| World Bank WDI observations | 349,178 |
| Empirical TFR target observations | 15,907 |
| WDI indicators requested | 31 |

The distinct-ISO3 count is the union across sources, not a count of sovereign states: WDI and empirical sources add country/area codes beyond the WPP age panel. The separate loc_id key is retained for WPP areas to avoid accidental joins where ISO3 mappings are not unique.

The WPP 19 January 2026 Togo demographic-indicator and population-exposure updates were both detected and applied in this run. Database SHA-256: df7d31fd429d71fe439553d551c0bb12b79d611878c619c6f9a4e53c4b68c6c8.

This build proves the initial intake and schema are reproducible. It does not mean every source in the inventory has already been ingested: WHO, UNICEF, UNESCO, ILOSTAT, family-planning, HFD/HFC, UNDP, OECD, WIID, Eurostat and registered microdata remain separate adapter milestones.


## Latest validated build with age-specific female mortality — 30 December 2026

The latest schema and quality-check build completed successfully on GitHub Actions run 52728926804, commit bd7f3b252d3294e21023dfc67b6cc2fc3765b929. The full database workflow validates all required tables, checks that historical female qx values are present and in [0,1], checks age-pyramid shares sum to 1 by WPP location/year/sex, and asserts that the historical predictor view contains no WPP projection rows.

The resulting artifact is fertility-demography-db-15 (ID 18232730214), retained until 30 March 2027. Its compressed archive is approximately 209.3 MB; the DuckDB file is 363,868,160 bytes. Database SHA-256: a79383c1585e9daeb57e0a023fb7931a36f500eb700251e6d40884ca14ab554d.

The build includes 1,771,338 historical female qx values. Aggregate data counts are unchanged from the first successful build: 2,291,459 long-form observations, 87 represented indicator codes, 3,614,487 single-age demographic rows, 751,527 age-pyramid rows, 3,614,487 cohort-population rows, 349,178 World Bank observations, and 15,907 empirical TFR target observations. All 114 Python tests passed on the same feature branch.


## Persistent project copy

The latest database is published as a durable GitHub Release asset, not as a Git blob: [fertility-demography-latest](https://github.com/ovodilen/FertilityForecastLab/releases/tag/fertility-demography-latest). Direct DuckDB download: [fertility_demography.duckdb](https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.duckdb). The workflow updates the assets in this release after a successful main build; it also preserves the 90-day Actions artifact for run-specific snapshots.


## Local HFD/HFC fertility overlay

HFD and HFC fertility observations are imported into a separate local DuckDB overlay at data/local/fertility_sources.duckdb. These tables are not added to the public fertility-demography-latest Release.

### HFD

Download HFD output ZIPs after registering and accepting the current HFD user agreement. The importer accepts the constructed output data files (for example births, exposure, ASFR, TFR, MAB, PPR and parity exposure). It deliberately ignores HFD Input Data files: those retain the original provider licences and must not be copied into this project database.

The HFD constructed output data are CC BY 4.0, but HFD asks users to cite the database and preferably direct other users to the HFD site because the files are revised regularly. This project therefore marks all imported HFD records as local-only by default.

Official sources: https://www.humanfertility.org/Data/ZippedDataFiles and https://www.humanfertility.org/Data/UserAgreement.

### HFC

Download the official standard-format ZIPs from https://www.fertilitydata.org/Data/ZippedDataFiles. Registration is not required. The importer supports standardized-age ASFR/CPFR, original-age-scale ASFR, and TFR/MAB archives, including total and birth-order files and male files where supplied.

The importer preserves the native period interval (Year1, Year2), age and age interval, age definition, sex, region, urban/rural dimension, origin, vitality, collection, source type, reference code, note, and split method. Values with missing marker "." are left missing rather than converted to zero. A period spanning multiple years remains an interval; it is not silently assigned to one calendar year. Birth-order-specific series are not combined with all-order totals.

HFC permits local work use and keeping a local copy with attribution, but written permission is required before republishing HFC data. The local overlay is therefore excluded from the public Release by default.

Official sources: https://www.fertilitydata.org/Data/ZippedDataFiles and https://www.fertilitydata.org/Project/Faq.

### Import locally

Download the public HFC archive set directly into the ignored local folder:

~~~bash
python scripts/download_fertility_sources.py --all-hfc
~~~

This requests the nine official ZIPs: standardized and original-age-scale ASFR (all orders, by order, and male where available) plus TFR/MAB (all orders, by order, and male). The downloader defaults to sequential requests to avoid source rate limits, retries transient network errors, reuses valid cached files, supports bounded concurrency when explicitly requested, and writes successes and failures with SHA-256 values to a local retrieval manifest. If one file is temporarily unavailable, the other archives are retained and can be imported; rerun the same command later to retry the missing file. Use --refresh to replace valid cached ZIPs, or --require-all to fail unless every selected archive downloads. No HFC data are committed or uploaded.

For HFD, register at the HFD site, accept its current user agreement, and download the constructed output ZIPs for the data types required by the model. The importer accepts multiple HFD ZIPs in a single run.

Then import all downloaded HFC ZIPs and any HFD output ZIPs:

~~~bash
python scripts/import_fertility_sources.py \
  --hfd-zip /path/to/HFD_asfr_output.zip \
  --hfd-zip /path/to/HFD_tfr_output.zip \
  --hfc-zip data/local/hfc/HFC_ASFRstand_TOT.zip \
  --hfc-zip data/local/hfc/HFC_ASFRstand_BO.zip \
  --hfc-zip data/local/hfc/m_HFC_ASFRstand_TOT.zip \
  --hfc-zip data/local/hfc/HFC_ASFR_TOT.zip \
  --hfc-zip data/local/hfc/HFC_ASFR_BO.zip \
  --hfc-zip data/local/hfc/m_HFC_ASFR_TOT.zip \
  --hfc-zip data/local/hfc/HFC_TFRMAB_TOT.zip \
  --hfc-zip data/local/hfc/HFC_TFRMAB_BO.zip \
  --hfc-zip data/local/hfc/m_HFC_TFRMAB_TOT.zip
~~~

The output is data/local/fertility_sources.duckdb, with fertility_observations, source_manifest and source_catalog tables. A sidecar manifest records archive hashes, file hashes, source, retrieval date and row counts. The manifest includes public_release_allowed=false; neither the HFD/HFC archives nor the local overlay are published by GitHub Actions.

For local model development, attach the overlay to the public database with DuckDB:

~~~sql
ATTACH 'data/local/fertility_sources.duckdb' AS fertility_sources (READ_ONLY);
SELECT source_id, indicator_code, COUNT(*) AS n
FROM fertility_sources.fertility_observations
GROUP BY source_id, indicator_code
ORDER BY source_id, indicator_code;
~~~

The overlay keeps each source's native period/age definitions. A later feature builder must explicitly choose compatible age scales, periods, and birth-order definitions before combining HFD/HFC with WPP or national series.
