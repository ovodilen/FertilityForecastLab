# Local fertility source overlay

This directory contains download instructions and a local-only HFD/HFC DuckDB overlay. It is intentionally not populated with source archives or database binaries in Git.

## Import

~~~bash
python scripts/import_fertility_sources.py \
  --hfd-zip /path/to/HFD_output.zip \
  --hfc-zip /path/to/HFC_ASFRstand_TOT.zip \
  --hfc-zip /path/to/HFC_ASFRstand_BO.zip \
  --hfc-zip /path/to/HFC_TFRMAB_TOT.zip
~~~

Output paths:

- fertility_sources.duckdb
- fertility_sources.manifest.json

The HFD parser accepts constructed output ZIPs only. It deliberately excludes HFD Input Data files, whose underlying provider licences differ by country. HFC archives may be used for local research with attribution; written permission is required before republication. Both sources are tagged public_release_allowed=false in this overlay. No HFD/HFC archives or database are uploaded by GitHub Actions.

For source-specific definitions, access, licensing and SQL examples, see the demographic database documentation (docs/demographic_database.md, section Local HFD/HFC fertility overlay).
