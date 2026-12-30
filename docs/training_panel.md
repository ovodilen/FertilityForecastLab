# FertilityFusionNet training panel

## Purpose and grain

The builder converts the source-aware DuckDB store into supervised forecast examples. One row represents:

`ISO3 × WPP location ID × forecast origin year × forecast horizon`.

The target is the project's **observed empirical annual-median TFR** at:

`target_year = origin_year + horizon`.

Only target rows marked as empirical observations are eligible. WPP scenario/projection values are never used as labels.

## Build locally

Download the current public demographic database Release into the repository:

~~~bash
mkdir -p data/database
curl -L --fail \
  https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.duckdb \
  -o data/database/fertility_demography.duckdb
curl -L --fail \
  https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.manifest.json \
  -o data/database/fertility_demography.manifest.json

python -m pip install -e ".[dev]"
python scripts/build_training_panel.py \
  --database data/database/fertility_demography.duckdb \
  --output-dir data/training \
  --start-origin-year 1960 \
  --end-origin-year 2024 \
  --horizons 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 \
  --feature-lag-years 1 \
  --cohort-lookback-years 10
~~~

The output directory contains:

- `ffn_training_panel.parquet`: model-ready rows and target TFR;
- `ffn_feature_catalog.csv`: feature names, source, units, roles and transformations;
- `ffn_feature_provenance.parquet`: country/origin-level source years and source coverage;
- `ffn_cohort_sequences.parquet`: long-form cohort histories for the FFN cohort encoder;
- `ffn_training_manifest.json`: parameters, counts, validation results and known vintage limitations.

Generated files under `data/training/` are ignored by Git. The scheduled/manual GitHub Actions workflow publishes the same files as a run-specific artifact; it does not place the derived panel in Git history.

## Temporal and leakage contract

For an example with origin year \(o\), configured feature lag \(L\), and horizon \(h\):

- `feature_year = o - L`;
- `target_year = o + h\);
- every observation used as an input must have a source year no later than `feature_year`;
- demographic features must be historical WPP rows with `is_projection = false`;
- predictor/target-proxy/target-component observations are selected only from non-projection rows;
- empirical TFR inputs are explicitly lagged; the future target is kept in `target_tfr` and is never pivoted into a predictor column.

The default `feature_lag_years=1` is conservative: inputs are cut off at the year before the forecast origin. TFR lag features whose exact lag year is later than that cutoff are left missing. The builder asserts both target-year and source-year ordering and writes a source-provenance table.

The database currently uses the latest WPP2024 retrospective historical estimates through 2023. A temporal cutoff stops year-level look-ahead but **does not** make this a genuine historical-vintage backtest: later WPP revisions may embody information unavailable at the original forecast origin. The manifest states this limitation explicitly. WDI values are likewise downloaded from the current API vintage, not from archived annual releases.

## Feature families

### Single-age fertility schedule

- WPP female ASFR at each single age 15–49, kept as separate features;
- ASFR-implied TFR (sum across ages), only when at least 30 age-specific values exist;
- ASFR-weighted mean age at birth;
- teen ASFR share (15–19) and age-35+ share (35–49).

ASFRs are retained as age-specific values. The summaries do not replace the full profile.

### Mortality and age structure

- WPP female age-specific probability of death \(q_x\), by single age;
- WPP five-year age-pyramid counts (log1p transformed) and within-sex population shares for female, male and both sexes;
- the exact source year(s) selected for the pyramid and age profile are included in provenance.

### Country-year and fertility-history indicators

- latest non-projection country-year observations at or before the feature cutoff;
- direct predictors remain separate from lagged target proxies/components;
- the feature name embeds the source ID and indicator code;
- empirical TFR history includes the latest available value, its source year/age, and exact 1-, 2-, 3- and 5-year lags (subject to the feature cutoff).

Missing values remain null. The builder does not silently replace unreported values with zero or impute them using future data. Imputation/scaling must be fitted inside each training fold.


## Cohort trajectory stream

The static wide panel is accompanied by a separate sequence file built from the database's `cohort_population` table. For each country/origin, it selects cohorts that are 15–49 years old at `feature_year` and retains their population trajectory over the preceding `cohort_lookback_years` (default: 10 years).

Each sequence row is keyed by country, location ID, origin, birth cohort and source year. It records:

- birth cohort and age at the feature cutoff;
- age at the historical source year and years before feature cutoff (zero at the latest input step);
- female, male and both-sex cohort population counts and log1p values;
- female share of the cohort and female-to-male ratio;
- female ASFR and female mortality probability (qx) at that cohort's age and calendar year;
- female population exposure and estimated births by maternal age (ASFR × exposure), plus their log1p forms.

Only `cohort_population` rows with `is_projection=false` and source years no later than `feature_year` are retained. The sequence file is keyed by `ISO3 × loc_id × origin_year` and is shared by all forecast horizons for that origin; join the static training labels on those keys. This representation allows a TCN/attention cohort encoder to follow the same birth cohort across time rather than treating every age band as an unrelated cross-section.

Cohort sequence fields are described in the same feature catalog. The manifest records sequence row counts, unique country/origin/cohort combinations, distinct birth-cohort years, lookback length and the cohort source-year leakage check. Raw supporting columns are catalogued separately from the 12 sequence inputs intended for the cohort encoder.

## HFD/HFC policy

The local HFD/HFC overlay is **not automatically joined** to this first panel. Its observations have distinct age definitions, interval periods, source strata and licence restrictions. A separate harmonization step must select compatible age scale, period definition, population scope and birth-order definition before those rows can be included as model inputs. In particular, HFC source-specific original-age-scale ASFR must not be averaged with standardized-age ASFR or with total-fertility rows.

The public demographic Release contains WPP/WDI and the project's empirical target panel only; it does not contain the local HFD/HFC archives or overlay.

## Evaluation guidance

Do not randomly split individual rows: horizons and forecast origins overlap heavily. Use rolling-origin evaluation and group all horizons from a given country/origin together. Report at least:

- metrics by horizon;
- metrics by country and by region/income grouping where available;
- country-held-out performance in addition to temporal holdouts;
- a baseline such as last-observed TFR / drift;
- calibration and interval coverage if probabilistic outputs are trained.

Any preprocessing that learns parameters (imputation, scaling, feature selection, target transformations) must be fit only on the training fold. Model selection must not use the test period.

This panel is a data-engineering milestone; it does not itself claim that FertilityFusionNet has been trained or that its forecast performance has been validated.
