# Initial parity distribution from Human Fertility Database inputs

**Roadmap:** R0-03 / F-03  
**Implementation:** local-only input importer and optional ABM initialization  
**Status:** implementation in this branch; CI and matched scientific validation pending.

## Why parity matters

The previous ABM initialized the number of children already born to women using a Poisson approximation derived from historical period ASFR. An age-specific mean fertility rate does not identify the distribution of women by parity. In particular, it can misstate the share of childless women and the mass at high parities.

The Human Fertility Database (HFD) supplies age- and parity-classified input data for some countries/areas. Where a suitable registered input file is available, this importer can build an age-specific parity distribution for the ABM. It is an optional country/source enhancement, not a 237-area global dataset. Countries without a suitable HFD snapshot retain the explicitly labelled model fallback.

## Source and licensing

Official HFD resources:

- [HFD data availability](https://www.humanfertility.org/Data/Availability)
- [HFD zipped data files](https://www.humanfertility.org/Data/ZippedDataFiles)
- [HFD user agreement](https://www.humanfertility.org/Data/UserAgreement)
- [HFD data formats](https://www.humanfertility.org/File/GetDocumentFree/Docs/formats.pdf)
- [HFD methodological protocol](https://www.humanfertility.org/File/GetDocument/Docs/methods.pdf)

HFD requires registration for access to input files. HFD's constructed database outputs and HFD Input Data have different distribution terms: input files inherit the original data providers' restrictions. **Do not commit, upload, publish, or include HFD input files or derivatives in public CI artifacts unless the relevant provider's licence explicitly permits it.** This implementation writes files only to the git-ignored `data/local/hfd/` directory and does not add HFD download credentials or raw files to GitHub Actions.

The importer preserves the source `PopName` separately from WPP `ISO3`. The user must explicitly map `--source-pop-name` to `--iso3`; the importer never assumes these identifiers are interchangeable. HFD `Area` is also retained and must be supplied explicitly when a source country has multiple areas.

## Accepted input semantics

The importer reads HFD `XXXparity.txt` input files, either individually or from a ZIP, and uses only:

- `Day=1`, `Month=1`: a point-in-time population count on 1 January. Rows with `Day="."` and/or `Month="."` are exposure measures and are **not** used to initialize a population stock.
- `AgeInt=1`, `Cohort="."`, `CohInt="."`: single-year age-classified rows, not cohort rows.
- Ages 15–49, with a complete row for every age.
- `Access=O` and `LDB=1`: open input observations included in HFD's Lexis database.
- Numeric parity categories with `ParityInt=1`, plus at most one open-ended top category with `ParityInt="+"`.
- One `Parity=TOT` control row per age. Known parity counts must sum to this total within a 0.5% relative tolerance (and one-person absolute tolerance). Unknown/confidential parity mass is not imputed; the importer rejects that age/year snapshot.

The current ABM requires one parity distribution for every reproductive age 15–49. Incomplete age coverage, duplicate categories, ambiguous intervals, overlapping top codes or mismatched totals fail closed.

### Time alignment

The default import policy requires a HFD parity snapshot from **the exact forecast-origin calendar year**. It does not carry an older census/parity distribution forward to a later WPP stock, because cohort ageing, births, deaths and migration would change the age-specific parity distribution. The helper can be used experimentally with an explicit positive `max_year_gap`, but the production CLI and runtime loader currently require a zero-year gap. A future cohort-transition/ageing method is needed before older snapshots can be projected to later origins.

The HFD snapshot is measured on 1 January while the WPP single-age stock is a mid-period population measure. The current integration applies the HFD *shares* to the WPP stock for the matching calendar year. This is a practical harmonization approximation, not an exact same-day merge. The selected source year, reference date, HFD `PopName`, `Area`, file hashes and top-code policy are recorded in the derived local file and run manifest.

## Top-coded parity

An open-ended parity group such as `6+` (numeric lower bound 6 and `ParityInt="+"`) is collapsed to the ABM's `max_parity` (default 6). A `5+` group is rejected when `max_parity=6`, because it includes women below the cap; the operator may explicitly set `max_parity=5` to use that top code. Exact categories above the configured maximum are grouped at the maximum. This is an explicit top-code assumption and must be included in sensitivity analysis; it does not claim that every woman in the open group has exactly the cap number of children.

## Import a registered local HFD input

After obtaining the input files through HFD under the applicable user/provider terms, run locally:

```bash
python scripts/import_hfd_parity.py \
  --input /secure/path/AUTparity.txt \
  --source-pop-name AUT \
  --iso3 AUT \
  --area-code 1 \
  --origin 2020
```

If `PopName` differs from the WPP ISO3, pass the exact HFD value for `--source-pop-name` and the verified WPP three-letter code for `--iso3`. Do not guess territorial mappings. If multiple HFD areas exist, `--area-code` is required. The command creates:

- `data/local/hfd/AUT_origin-2020_parity.csv`: normalized age/parity shares and provenance;
- `data/local/hfd/AUT_origin-2020_parity.manifest.json`: source ZIP/file hashes, source identity, area, reference date, year gap, top-code rule, distribution hash and non-public-release policy.

Neither file is tracked by Git because the entire `data/local/hfd/` directory is ignored.

## Use it in ABM

Single-country forecast:

```bash
python scripts/run_abm.py \
  --country AUT \
  --origin 2020 \
  --hfd-parity-dir data/local/hfd \
  --out reports/local/AUT_abm.csv
```

Historical backtest and prototype/replicate/nested sensitivity scripts accept the same optional `--hfd-parity-dir` argument. The full-world scenario runner also accepts it; only countries with an exact `ISO3_origin-YEAR_parity.csv` file use HFD parity. Missing files use the existing Poisson cohort approximation and outputs/manifest explicitly report the source for every country-origin. A present but invalid/mismatched file stops the run instead of silently falling back.

No registered HFD inputs are downloaded in public CI. The normal public workflows therefore continue to use the explicit Poisson fallback unless the operator has lawful local HFD files.

## Current limitations and next validation

1. HFD coverage is partial and does not replace the parity source for all WPP areas.
2. Current parity shares are matched to WPP same-year stocks; exact census/register geography and WPP territory must be checked.
3. The 1 January snapshot vs WPP mid-period stock timing is approximate.
4. The open-ended parity collapse to `max_parity` needs a sensitivity experiment.
5. The ABM's age/parity transition logic, births, deaths and migration still need demographic accounting validation.
6. Generic latent behavioural priors (desired family size, education, income, housing and behaviour) remain uncalibrated. HFD parity alone does not solve F-04.
7. Forecast improvement must be tested on untouched historical country-origin cohorts; parity data must not leak future information into a forecast origin.

R0-03 remains **IN PROGRESS** until parity initialization is empirically grounded for covered countries, fallback coverage is quantified, top-coding is stress-tested, and matched forecast/backtest results show acceptable accuracy and predictive calibration.
