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

## First real-data pilot

The first complete WPP2024 historical pilot has finished successfully. The [GitHub Actions run and downloadable data artifact](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52396905246) contain the processed age-specific WPP panel, empirical TFR inputs, forecast files, hashes and report.

The ABM was run for Russia, China, the United States, India and Nigeria; forecast origins 1995, 2000 and 2006; a 15-year horizon; 10 stochastic replicates and 32 agents per age. NeuralTFR and BayesTFR recorded upstream forecasts were used for the comparison.

### Initial common-cohort results

All three methods were scored on the same 225 country-origin-year cells from the five-country intersection. Lower is better.

| Model | MAE | RMSE | sMAPE |
|---|---:|---:|---:|
| NeuralTFR | 0.2092 | 0.3227 | 8.06% |
| ABM reconstruction | 0.2707 | 0.3506 | 13.31% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% |

These are exploratory results, not a global ranking. There are only five independent country clusters. NeuralTFR is best by point error in this small pilot. The ABM's current predictive intervals are under-dispersed and have poor coverage; the model is not yet at NeuralTFR parity.

The detailed methodology, results by forecast origin, country-level errors, paired tests and limitations are in [the pilot report](reports/pilot/first-five-country-results.md), with CSV score tables alongside it.

## Evaluation design

The primary comparison uses a common 15-year rolling-origin backtest at origins **1995, 2000 and 2006**. Each model is trained only on data values available on or before its forecast origin; only reported observations are scored; and each paired comparison uses identical country-origin-year cells across methods.

Metrics include MAE, RMSE, sMAPE, pinball loss, 80%/95% interval coverage and Winkler interval score. Pairwise model losses are compared with country-level bootstrap intervals and Holm adjustment.

Historical inputs use the current WPP2024 and current empirical-TFR data vintages. This excludes future-year observations but does not reproduce the precise statistical revisions available to forecasters in 1995, 2000 or 2006. It is not yet a strict real-time vintage backtest.

The separate long-run analysis considers scenarios through 2100. The published NeuralTFR predicts 15 years ahead, so its direct 2023 forecast ends in 2038. Any extension beyond 2038 is a recursive extrapolation or a separately trained model, not the published NeuralTFR forecast.

## Current scientific limits

- The ABM is a fertility-focused reconstruction, not the original authors' 193-country digital twin.
- The ABM's education, income, housing and reproductive-behaviour attributes still use explicit latent priors; they are not estimated from harmonized individual survey microdata.
- The current ABM does not include male/couple matching, detailed kinship networks or international migration.
- Its intervals capture stochastic simulation only. They do not yet include behavioural-parameter, data-vintage, migration or model-structure uncertainty.
- NeuralTFR and BayesTFR are imported as recorded upstream forecasts in the pilot; no fresh training or MCMC was executed in the workflow.
- Full-world backtests and the 2100 scenario comparison remain to be done.

See [STATUS.md](STATUS.md), [docs/model_specification.md](docs/model_specification.md) and [docs/evaluation_protocol.md](docs/evaluation_protocol.md).

## Sources

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR

## Licences

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to their own provider terms. See LICENSE and docs/data_sources.md.
