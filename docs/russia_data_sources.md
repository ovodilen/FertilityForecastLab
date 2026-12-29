# Russian fertility and mortality data

This document defines the source policy for country-specific Russian inputs.
It keeps the source series distinct from the WPP2024 global panel until each
series has been mapped, checked and validated.

## Russian Fertility Database (HSE University)

Source: <https://demogr.hse.ru/RFD/>

The International Laboratory for Population and Health at HSE University
publishes the Russian Fertility Database (RFD). The current page describes
calendar-period indicators for 1946-2023 and cohort indicators for women born
in 1932-1988. The inputs are based on Rosstat population statistics and
historical material documented by the authors.

The database includes:
- single-year age-specific fertility rates (ASFR), including all births and
  birth-order components;
- period TFR and TFR by birth order;
- mean age at birth and mean age by birth order;
- cohort ASFR, cumulative cohort fertility, fertility tables and parity
  distributions.

The HSE RFD is published under **Creative Commons Attribution 4.0
International (CC BY 4.0)**. The source workbooks may therefore be kept in the
public repository, provided that attribution and the source link are retained.

### Source limitations to preserve

- The period and cohort indicators refer to Russia within the borders as of
  17 March 2014. They must not be silently treated as a post-2014 territorial
  series.
- For 1956-1958, one-year maternal-age birth counts were interpolated from
  five-year age groups using a quadratic spline.
- Birth-order data for 1999-2010 were proportionally imputed where registration
  data did not contain complete birth-order information. The all-birth ASFR
  schedule is the preferred input for the ABM primary model; birth-order
  components should be used only with this limitation explicitly disclosed.
- The RFD ASFR is defined as births to mothers of age x divided by female
  person-years at age x. The rate is a births-per-woman-year measure; do not
  apply a second division by 1,000 unless the workbook explicitly stores rates
  per 1,000.
- The youngest ASFR field (`BraOAT15` / `age_15`) is the provider's 15-and-younger
  group; ages 16-49 are single-year age groups.
- The latest RFD page reports data through 2023. The 2024 data are used in
  population exposures in its denominator, not as 2024 fertility observations.

### Download and attribution

`scripts/download_rfd.py` retrieves the three period
workbooks linked from the HSE RFD page and records the exact source URLs and
SHA-256 hashes in `manifest.json`. `scripts/import_rfd_workbooks.py` normalizes
the verified workbook sheets into `data/processed/russia_hse_rfd_asfr.csv.xz`
and `data/processed/russia_hse_rfd_period.csv.xz`. The workbook schemas are
also inspected by `scripts/inspect_rfd_workbooks.py`.

Recommended attribution:

> Russian Fertility Database. International Laboratory for Population and
> Health, HSE University (Moscow, Russia). Available at
> https://demogr.hse.ru/RFD (data downloaded on [date]).

Reference data paper: Churilova, E. V., Andreev, E. M., Chertenkov, K. O.,
Kishenin, P. A., Rodina, O. A., & Sokolova, V. V. (2024). Russian Fertility
Database. *Population and Economics*, 8(4), 138-149.
<https://doi.org/10.3897/popecon.8.e135073>.

## Russian Fertility and Mortality Database (NES)

Source: <https://www.nes.ru/research-main/research-centers/demogr/demogr-fermort-data>

The New Economic School database (RusFMD) contains detailed regional
indicators. Its published data description documents:
- fertility rates by single maternal ages for Russia and regions for
  1989-2014, plus earlier national rates;
- female and male mortality rates by single age for Russia and regions for
  1989-2014;
- mortality by cause, sex and five-year age group for selected periods.

This source is valuable for historical regional analysis and for comparing
Russian single-age mortality schedules with WPP. It is not a current
replacement for WPP2024: its documented regional single-age series end in
2014, and its territory codes / coverage need harmonization before use.

**Important redistribution restriction:** the NES user agreement says that
the data are for scientific research only, that use for commercial purposes
is not allowed, and that data may not be published in part or in whole or
transferred to other users. For that reason, the original NES data files must
not be committed to this public repository or included in public workflow
artifacts. A local analysis may use files obtained directly by the researcher
under the provider's terms, but those files must remain outside Git and outside
public build artifacts.

The project includes `src/fertility_lab/nes_fermort.py` and
`scripts/import_nes_fermort.py` as a local-only import adapter. Download the
fertility and mortality TXT files directly from the NES page, then run:

```bash
python scripts/import_nes_fermort.py \
  --fertility-file /path/to/BRa1989-2014.txt \
  --mortality-file /path/to/DRa1989-2014.txt
```

The importer's input filenames may have a different terminal year; it reads
the actual year range from each file and records it in the local manifest.

**Vintage and territorial caveats.** The detailed technical-description PDF lists the principal regional annual series through 2014. NES announced in August 2017 that 2016 data had been added; the School's 2018 self-assessment says the database then covered indicators through 2017 inclusive. The importer therefore records the actual first and last year in each local file rather than hard-coding 2014, 2016 or 2017.

The technical description places the 1989-2014 territorial codes on the administrative division at the beginning of 2012. It also documents missing territory/year observations (including changing availability for the Nenets, Khanty-Mansi and Yamalo-Nenets autonomous okrugs, Ingushetia, Chechnya and adjacent territories); Chechnya and Ingushetia are combined under code `1196` through 1992. National values for 2014 exclude Crimea and Sevastopol. Unknown maternal ages and unknown ages at death are redistributed proportionally across age groups. Birth-order data are especially incomplete after 1999, so the all-birth ASFR file is the preferred fertility input.
It divides the source coefficients per 1,000,000 by 1,000,000, while keeping
the provider's region, settlement and sex codes intact. It writes normalized
files only under `data/local/russia_nes/`, which is ignored by Git. It does
not publish source observations, map historical region codes to WPP ISO3,
infer sex-code meanings, or treat central death rates `m_x` as life-table
probabilities `q_x`.

## Intended integration into FertilityForecastLab

1. Keep WPP2024 as the common source for all countries and for the international
   comparison.
2. HSE RFD is integrated as a **Russia-only historical fertility override**
   for ABM when `--russia-rfd-asfr` is passed. Preserve the native RFD values and
   the WPP values side by side.
3. For ABM, use RFD all-birth ASFR for Russian historical age schedules and
   derive/verify TFR by summing ages 15-49. Do not mix in RFD birth-order
   components for years where the provider documents imputation without an
   explicit sensitivity analysis.
4. Keep RFD period TFR separate from the external empirical TFR panel used by
   NeuralTFR and BayesTFR. A source change for the ABM must not silently change
   the input panel of the other methods.
5. For mortality, retain WPP2024 in the global model. Use NES historical
   mortality only for locally licensed comparison or validation until a
   redistributable current single-age Russian series is available.
6. Record data source, download date, territorial definition, unit, native
   age bands, missingness and SHA-256 for each input revision.
