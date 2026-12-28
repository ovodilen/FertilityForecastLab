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

The CI workflow runs the Python unit tests on pushes and pull requests.

## Data pipeline

The WPP2024 single-age panel supplies ASFR, female population exposure and female mortality schedules:

```bash
python scripts/download_wpp.py --out data/raw/wpp2024
python scripts/prepare_wpp.py --input data/raw/wpp2024
```

NeuralTFR is kept as an external dependency, not copied or relicensed:

```bash
git clone https://github.com/FaMori/NeuralTFR.git external/NeuralTFR
git -C external/NeuralTFR checkout 376fb7611a368f9e79d739a36612981cc35e77d7
```

Then prepare the empirical observed-TFR panel and origin-specific BayesTFR inputs using the scripts and instructions in docs/, R/README.md and STATUS.md.

## Evaluation design

The primary comparison uses a common 15-year rolling-origin backtest at origins **1995, 2000 and 2006**. Each model is trained only on data available at its forecast origin; only reported observations are scored; and each paired comparison uses identical country-origin-year cells across methods.

Metrics include MAE, RMSE, sMAPE, pinball loss, 80%/95% interval coverage and Winkler interval score. Pairwise model losses are compared with country-level bootstrap intervals and Holm adjustment.

The separate long-run analysis considers scenarios through 2100. The published NeuralTFR predicts 15 years ahead, so its direct 2023 forecast ends in 2038. Any extension beyond 2038 is a recursive extrapolation or a separately trained model, not the published NeuralTFR forecast.

## Current status and scientific limits

- The weighted female-agent fertility reconstruction and common forecast/evaluation schema are implemented.
- WPP2024 download and panel-building scripts are present.
- NeuralTFR and BayesTFR importers and the BayesTFR R runner are present.
- **16 Python unit tests and 12 CLI smoke tests pass locally.**
- Full WPP download, full-world ABM runs, BayesTFR MCMC and the complete three-model backtest have not yet been executed in this environment.
- There is no evidence yet that the ABM matches or outperforms NeuralTFR. Such a conclusion requires the complete historical backtests and independent calibration.

The ABM v0.1 uses explicit latent priors where worldwide microdata are unavailable. It does not yet include male/couple matching, detailed kinship networks or international migration. See STATUS.md, docs/model_specification.md and docs/evaluation_protocol.md.

## Sources

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR

## Licences

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to their own provider terms. See LICENSE and docs/data_sources.md.
