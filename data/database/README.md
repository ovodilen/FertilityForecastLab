# Fertility demographic database

The project database is stored as a persistent GitHub Release asset so the 300+ MB binary does not inflate every Git clone or the repository's Git history.

## Download the latest DuckDB file

Direct download:

https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.duckdb

Download into this directory:

~~~bash
curl -L \
  https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.duckdb \
  -o data/database/fertility_demography.duckdb
curl -L \
  https://github.com/ovodilen/FertilityForecastLab/releases/download/fertility-demography-latest/fertility_demography.manifest.json \
  -o data/database/fertility_demography.manifest.json
~~~

Or use GitHub CLI:

~~~bash
gh release download fertility-demography-latest \
  --repo ovodilen/FertilityForecastLab \
  --pattern fertility_demography.duckdb \
  --dir data/database
~~~

Verify the downloaded database against the SHA-256 value in fertility_demography.manifest.json before training. The manifest also records row counts, source versions, retrieval metadata and whether the 19 January 2026 Togo updates were applied.

The latest run-specific ZIP remains available as a 90-day GitHub Actions artifact. The stable Release URL above always points to the most recently successful build on main.

See [the database specification](../../docs/demographic_database.md) for schema, sources, licensing and feature-leakage rules.


## Release lifecycle

The stable Release asset is updated only by a successful database build on the `main` branch. Builds on pull-request and feature branches deliberately publish only run-specific Actions artifacts; they do not overwrite the project-wide Release. This keeps experimental or unreviewed datasets from becoming the default training input.
