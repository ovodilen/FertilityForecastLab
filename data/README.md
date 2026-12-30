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

## Generated demographic database

The canonical age-structured demographic and social database is a DuckDB file published as the persistent GitHub Release asset fertility-demography-latest. The Release also contains the database manifest and WPP retrieval manifest. The large binary is intentionally not committed to Git history.

Download instructions, the direct URL and checksum-verification steps are maintained in [data/database/README.md](database/README.md).
