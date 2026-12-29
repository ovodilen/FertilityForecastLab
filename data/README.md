# Project data

Normalized datasets used by the fertility forecasting workflows.

| File | Contents |
|---|---|
| processed/wpp2024_fertility_age.csv.gz | WPP2024 Medium single-age female exposure, mortality qx and ASFR, 237 ISO3 territories, 1950–2100, ages 0–100. |
| processed/empirical_tfr.csv | Annual median observed TFR panel used for calibration and evaluation. |
| processed/empirical_tfr_raw.csv | Deduplicated raw observed TFR records before annual aggregation. |
| processed/wpp_manifest_retrieval.json | Official UN source URLs, retrieval metadata, file sizes and SHA-256 hashes. |
| processed/russia_hse_rfd_asfr.csv.xz | HSE Russian all-birth ASFR by maternal age, 1946-2023; CC BY 4.0. Used for RUS ABM when explicitly enabled. |
| processed/russia_hse_rfd_period.csv.xz | HSE Russian period TFR by birth order and mean age at birth, 1946-2023; CC BY 4.0. |
| sources/russia_rfd_source.json | HSE RFD authorship, source, licence, territorial definition and known data limitations. |

## Sources and licenses

- WPP2024: United Nations DESA, Population Division, https://population.un.org/wpp/, CC BY 3.0 IGO.
- Observed TFR source: FaMori/NeuralTFR, pinned commit 376fb7611a368f9e79d739a36612981cc35e77d7. Consult upstream license and attribution terms.
- Russian Fertility Database: HSE University, CC BY 4.0; cite Churilova et al. (2024), DOI 10.3897/popecon.8.e135073. See docs/russia_data_sources.md.

Original WPP downloads are retrieved reproducibly by scripts/download_wpp.py and are not duplicated in Git history. The normalized panel is sufficient for running ABM without repeating WPP preprocessing.
