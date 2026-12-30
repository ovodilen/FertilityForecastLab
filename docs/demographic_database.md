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

The normalized project ASFR panel is also ingested. The WPP age-specific population and deaths files are published in thousands; the database converts these counts to persons. Population exposure is converted to person-years. The age-specific death rate is derived as deaths divided by matching exposure and multiplied by 1,000.

The annual demographic-indicator table preserves its published units and all numeric indicator columns, with indicator names/units taken from the WPP notes file where available. It includes total births, total deaths, crude birth/death rates, population, TFR, life expectancy, growth and other published fields.

WPP years through 2023 are tagged model_estimate; 2024 onward is tagged projection. Do not describe the historical estimates as raw observed vital registrations. The builder applies the January 2026 Togo demographic-indicator and single-age population-exposure updates when those exact update files are present in the official archive. The update does not turn the entire WPP2024 vintage into a new WPP revision.

WPP source: https://population.un.org/wpp/  
Licence: CC BY 3.0 IGO. Required attribution: United Nations, Department of Economic and Social Affairs, Population Division (2024), *World Population Prospects 2024, Online Edition*.

### World Development Indicators

The first intake queries a curated list of 30 indicator codes through the World Bank Indicators API v2, for 1960-2026. Categories include:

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
| observations | country/area × year × optional age × optional sex × indicator | Canonical long-form fact table |
| indicator_catalog | indicator | Name, unit, category, source and feature role |
| source_catalog | source | Access, licence, URL and intake status |
| source_manifest | source asset / indicator request | URL, hash, byte size or row count, retrieval time and status |
| geo_dimension | ISO3 area | Harmonized location key and display name |
| age_pyramid | area × year × age group × sex | Five-year age bands plus 100+, counts and within-sex shares |
| cohort_population | area × birth cohort × year × sex | Population tracked along Lexis-diagram cohort diagonals |
| historical_predictors | source observation | Historical inputs marked as direct predictors |
| historical_lagged_inputs | source observation | Fertility target proxies and age-specific fertility components that require lags |
| target_tfr | area × year | Empirical annual TFR target observations |

The canonical fact columns are:

iso3, geo_name, year, age, sex, birth_cohort, age_group, indicator_code, value, unit, category, source_id, source_release, observation_status, is_projection, feature_role, source_note.

Age and sex are nullable because many socioeconomic series are country-year observations. For single-age rows, birth_cohort is approximated as year - age; this is an annual mid-year alignment, not an exact birth date.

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
SELECT iso3, year, age_group, sex, population, share_of_sex_population
FROM age_pyramid
WHERE iso3 = 'RUS' AND year BETWEEN 1990 AND 2023
ORDER BY year, sex, age_group_start;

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
