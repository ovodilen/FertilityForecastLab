# Local fertility source overlay

This directory contains download instructions and a local-only HFD/HFC DuckDB overlay. It is intentionally not populated with source archives or database binaries in Git.

## Download and import

Download all nine public HFC ZIPs into this ignored local directory:

~~~bash
python scripts/download_fertility_sources.py --all-hfc
~~~

The download manifest records all successful ZIPs and any failed URLs. Downloads are sequential by default to avoid rate limits. Rerun the same command to retry missing files; use --workers to increase concurrency deliberately, --refresh to update cached ZIPs or --require-all to require all nine files.

Import multiple HFD output archives (after registration) and HFC ZIPs:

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

Output paths:

- fertility_sources.duckdb
- fertility_sources.manifest.json

The HFD parser accepts constructed output ZIPs only. It deliberately excludes HFD Input Data files, whose underlying provider licences differ by country. HFC archives may be used for local research with attribution; written permission is required before republication. Both sources are tagged public_release_allowed=false in this overlay. No HFD/HFC archives or database are uploaded by GitHub Actions.

For source-specific definitions, access, licensing and SQL examples, see the demographic database documentation (docs/demographic_database.md, section Local HFD/HFC fertility overlay).
