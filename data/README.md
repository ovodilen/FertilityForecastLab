# Project data

Normalized datasets used by the fertility forecasting workflows.

| File | Contents |
|---|---|
| processed/wpp2024_fertility_age.csv.gz | WPP2024 Medium single-age female exposure, mortality qx and ASFR, 237 ISO3 territories, 1950-2100, ages 0-100. |
| processed/empirical_tfr.csv | Annual median observed TFR panel used for calibration and evaluation. |
| processed/empirical_tfr_raw.csv | Deduplicated raw observed TFR records before annual aggregation. |
| processed/russia_hse_rfd_asfr.csv.xz | HSE Russian Fertility Database all-birth ASFR, 1946-2023, births per woman-year, ages 15-and-younger and 16-49. |
| processed/russia_hse_rfd_period.csv.xz | HSE Russian Fertility Database period TFR by birth order and mean age at birth, 1946-2023. |
| processed/wpp_manifest_retrieval.json | Official UN source URLs, retrieval metadata, file sizes and SHA-256 hashes. |
| sources/fertility_national_2025_tfr.csv | Official national TFR observations for 2024-2025 from Australia, Canada, France, Indonesia, Italy, Japan, South Korea and New Zealand; each row retains source, method/status, publication date and URL. |
| sources/fertility_2026_partial.csv | 2026 monthly births and rolling-period fertility indicators from national statistical offices; monitoring only, not annual TFR training data. |

## Sources and licenses

- WPP2024: United Nations DESA, Population Division, https://population.un.org/wpp/, CC BY 3.0 IGO.
- Observed TFR source: FaMori/NeuralTFR, pinned commit 376fb7611a368f9e79d739a36612981cc35e77d7. Consult upstream license and attribution terms.
- Human Fertility Collection: Max Planck Institute for Demographic Research and Vienna Institute of Demography, https://www.fertilitydata.org. The project downloads HFC into the temporary training environment, records its source URL, download date, SHA-256 and aggregate coverage counts, but does not republish individual HFC records. Cite HFC and original country-level providers in derivative outputs.
- Human Fertility Database: Max Planck Institute for Demographic Research and Vienna Institute of Demography, https://www.humanfertility.org. HFD-derived indicators are CC BY 4.0; input data retain their original providers' terms.
- National TFR supplement: Australian Bureau of Statistics, Statistics Canada, INSEE, BPS-Statistics Indonesia, Istat, Japan MHLW, South Korea Ministry of Data and Statistics, and Stats NZ. The national file preserves source URLs, publication dates, methods and statuses; survey-based and provisional estimates are labelled separately.
- HSE Russian Fertility Database (RFD): CC BY 4.0. Attribute the International Laboratory for Population and Health, HSE University, and cite Churilova et al. (2024), https://doi.org/10.3897/popecon.8.e135073. The series describes Russia within borders as of 17 March 2014.

Original WPP downloads are retrieved reproducibly by scripts/download_wpp.py and are not duplicated in Git history. The normalized WPP panel is sufficient for running ABM without repeating WPP preprocessing. The HSE RFD source workbooks are retrieved by scripts/download_rfd.py; the normalized HSE series above are tracked under their CC BY 4.0 terms.

The NES Russian Fertility and Mortality Database has more restrictive terms. No NES observations, raw or normalized, are tracked or published in this repository. Only source metadata and an optional local-only importer are suitable for public GitHub; downloaded NES observations must remain local under the provider's agreement.

## IHME GBD 2021

The GBD 2021 TFR source file is read from the pinned external NeuralTFR checkout at external/NeuralTFR/data/raw/gbd2021/GBD_1950_2100_TFR.CSV. It is not stored in this repository. The import script writes a temporary country-year forecast file for the long-run job; that file is excluded from public artifacts under IHME's user agreement. Public reports retain only aggregate cross-country results and the required attribution. Use is non-commercial only. See docs/data_sources.md.
