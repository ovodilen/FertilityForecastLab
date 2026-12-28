# Fertility Forecast Lab

**Reproducible comparison of agent-based fertility microsimulation, NeuralTFR and BayesTFR.**

This repository is a research implementation of three distinct approaches:

1. **Agent-based model (ABM):** fertility-focused reconstruction of the high-level design in Makarov et al. (2023). It is not the authors' original simulator; the paper does not publish the exact birth-decision equations, fitted parameters, micro-population or source code.
2. **NeuralTFR:** published GRU encoder-decoder model and recorded forecasts, used as an external pinned reference: https://github.com/FaMori/NeuralTFR
3. **BayesTFR:** the Bayesian hierarchical fertility model implemented by the R package used in the UN projection framework: https://cran.r-project.org/package=bayesTFR

## Get started

```bash
git clone https://github.com/ovodilen/FertilityForecastLab.git
cd FertilityForecastLab
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS:      source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
```

GitHub Actions runs the unit tests on pushes and pull requests.

## Data pipeline

The WPP2024 single-age panel supplies ASFR, female population exposure and female mortality schedules. The downloader resolves file paths from the UN catalogue, verifies HTTP byte counts and records SHA-256 hashes. It also retrieves the **19 January 2026 Togo interim update** and applies the revised population-exposure rows. The UN release note says fertility and mortality rates were unchanged in that update. See the [official WPP release note](https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf).

```bash
python scripts/download_wpp.py --out data/raw/wpp2024
python scripts/prepare_wpp.py --input data/raw/wpp2024
```

The WPP ASFR age profile is scaled to the annual median observed TFR from the same empirical panel used for the comparator models. Only information available on or before a forecast origin enters an historical backtest. The WPP age shape is retained, while the aggregate observed TFR level is harmonized across sources.

NeuralTFR is kept as an external dependency, not copied or relicensed:

```bash
git clone https://github.com/FaMori/NeuralTFR.git external/NeuralTFR
git -C external/NeuralTFR checkout 376fb7611a368f9e79d739a36612981cc35e77d7
```

Then prepare the empirical observed-TFR panel and origin-specific BayesTFR inputs using the scripts and instructions in docs/, R/README.md and STATUS.md.

## Reproducible pilot

The [data-pilot GitHub Actions workflow](https://github.com/ovodilen/FertilityForecastLab/actions/workflows/data-pilot.yml) downloads WPP, builds the single-age panel, imports the pinned NeuralTFR and recorded BayesTFR forecasts, runs the ABM pilot, evaluates the common outcomes and uploads the processed data and reports as a workflow artifact.

The first pilot uses Russia, China, the United States, India and Nigeria; forecast origins 1995, 2000 and 2006; a 15-year horizon; 10 ABM replicates and 32 agents per age. This is diagnostic only, not a global ranking. NeuralTFR and BayesTFR are imported as recorded upstream forecasts; they are not retrained in this workflow.

## Evaluation design

The primary comparison uses a common 15-year rolling-origin backtest at origins **1995, 2000 and 2006**. Each model is trained only on data available at its forecast origin; only reported observations are scored; and each paired comparison uses identical country-origin-year cells across methods.

Metrics include MAE, RMSE, sMAPE, pinball loss, 80%/95% interval coverage and Winkler interval score. Pairwise model losses are compared with country-level bootstrap intervals and Holm adjustment.

The separate long-run analysis considers scenarios through 2100. The published NeuralTFR predicts 15 years ahead, so its direct 2023 forecast ends in 2038. Any extension beyond 2038 is a recursive extrapolation or a separately trained model, not the published NeuralTFR forecast.

## Current status and scientific limits

- Weighted female-agent fertility reconstruction and common forecast/evaluation schema are implemented.
- WPP2024 streaming download and single-age panel preparation are implemented, including the Togo population-exposure correction.
- Empirical TFR preparation preserves source rows, excludes projection records where flagged, and retains unmapped rows in the raw audit file.
- NeuralTFR and BayesTFR forecast importers and the BayesTFR R runner are present.
- **19 Python unit tests pass locally and in GitHub Actions.**
- The current data-pilot workflow is the route to full real-data validation; do not infer model superiority before the historical experiment completes.

The ABM v0.1 uses explicit latent priors where worldwide microdata are unavailable. It does not yet include male/couple matching, detailed kinship networks or international migration. Its behavioural coefficients are not yet estimated from harmonized individual survey microdata. See STATUS.md, docs/model_specification.md and docs/evaluation_protocol.md.

## Sources

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR

## Licences

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to their own provider terms. See LICENSE and docs/data_sources.md.
