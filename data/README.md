# Project data

Normalized datasets used by the fertility forecasting workflows.

| File | Contents |
|---|---|
| processed/wpp2024_fertility_age.csv.gz | WPP2024 Medium single-age female exposure, mortality qx and ASFR, 237 ISO3 territories, 1950–2100, ages 0–100. |
| processed/empirical_tfr.csv | Annual median observed TFR panel used for calibration and evaluation. |
| processed/empirical_tfr_raw.csv | Deduplicated raw observed TFR records before annual aggregation. |
| processed/wpp_manifest_retrieval.json | Official UN source URLs, retrieval metadata, file sizes and SHA-256 hashes. |

## Sources and licenses

- WPP2024: United Nations DESA, Population Division, https://population.un.org/wpp/, CC BY 3.0 IGO.
- Observed TFR source: FaMori/NeuralTFR, pinned commit 376fb7611a368f9e79d739a36612981cc35e77d7. Consult upstream license and attribution terms.

Original WPP downloads are retrieved reproducibly by scripts/download_wpp.py and are not duplicated in Git history. The normalized panel is sufficient for running ABM without repeating WPP preprocessing.

## IHME GBD 2021

The GBD 2021 TFR source file is read from the pinned external NeuralTFR checkout at `external/NeuralTFR/data/raw/gbd2021/GBD_1950_2100_TFR.CSV`. It is not stored in this repository. The import script writes a temporary country-year forecast file for the long-run job; that file is excluded from public artifacts under IHME's user agreement. Public reports retain only aggregate cross-country results and the required attribution. Use is non-commercial only. See `docs/data_sources.md`.
