# Fertility Forecast Lab

**Reproducible comparison of agent-based fertility microsimulation, NeuralTFR and BayesTFR.**

This repository implements and compares three approaches:

1. **Agent-based model (ABM):** fertility-focused reconstruction of the high-level design in Makarov et al. (2023). It is not the authors' original simulator; the paper does not publish the exact birth-decision equations, fitted parameters, micro-population or original source code.
2. **NeuralTFR:** published GRU encoder-decoder model and recorded forecasts, used as an external pinned reference: https://github.com/FaMori/NeuralTFR
3. **BayesTFR:** Bayesian hierarchical fertility forecasting model implemented by the R package used in the UN projection framework: https://cran.r-project.org/package=bayesTFR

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

GitHub Actions currently passes **24 Python tests**. Latest successful CI: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402622066

## Real data and reproducibility

The project downloads official WPP2024 single-age ASFR, female population exposure and female mortality data. Its pipeline streams selected columns, records SHA-256 hashes, and applies the UN **19 January 2026 Togo population-exposure update**; the UN says fertility and mortality rates were unchanged in that update. Official note: https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf

The completed WPP panel contains 3,614,487 rows, 237 mapped territories, years 1950–2100 and ages 0–100. The observed empirical-TFR panel contains 15,907 observed country-years for 230 territories.

```bash
python scripts/download_wpp.py --out data/raw/wpp2024
python scripts/prepare_wpp.py --input data/raw/wpp2024
```

NeuralTFR is kept as an external dependency, not copied or relicensed:

```bash
git clone https://github.com/FaMori/NeuralTFR.git external/NeuralTFR
git -C external/NeuralTFR checkout 376fb7611a368f9e79d739a36612981cc35e77d7
```

## ABM v0.2: representative-agent events

Each row in the ABM state table records an integer number of representative agents and a separate per-agent expansion weight. Births and survival are sampled at representative-agent level; the weights translate simulated events into represented population counts. Compression merges agents only when both their simulated states and unit weights agree. This corrects the former aggregate-population draw, which suppressed simulation uncertainty.

Agent attributes for education, income, housing and reproductive behaviour still use explicit latent priors, not harmonized microdata estimates. The current ABM does not yet include male/couple matching, detailed kinship networks, migration or endogenous macro-social transitions. Its intervals cover stochastic agent events conditional on fixed priors and model structure, not full demographic forecast uncertainty.

## Historical 15-year backtest: first v0.2 results

The v0.2 historical pilot uses WPP2024 and the recorded upstream NeuralTFR/BayesTFR forecasts at origins 1995, 2000 and 2006. The ABM is run for China, India, Nigeria, Russia and the United States, with 10 stochastic replicates and 32 representatives per single age. All three methods are scored on the same **225 observed country-origin-year cells** across these five countries.

| Model | MAE ↓ | RMSE ↓ | sMAPE ↓ | 80% coverage | 95% coverage |
|---|---:|---:|---:|---:|---:|
| NeuralTFR | **0.2092** | **0.3227** | **8.06%** | 84.0% | 94.7% |
| BayesTFR | 0.2828 | 0.5010 | 8.71% | 87.6% | 99.1% |
| ABM v0.2 | 0.2867 | 0.3677 | 14.09% | 58.2% | 68.9% |

NeuralTFR has the lowest point errors in this diagnostic sample. ABM's pooled MAE is only 0.0039 above BayesTFR and its RMSE is lower, but its sMAPE and interval scores are worse. ABM predictive intervals remain under-dispersed. No pairwise point-error advantage is statistically significant after Holm correction; there are only five independent country clusters.

Completed workflow and artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52401164179

Detailed results, scores by origin, country MAE and paired tests: [v0.2 representative-agent report](reports/pilot/v0.2-representative-agent-results.md). The earlier ABM v0.1 report is retained as a superseded audit baseline.

## Long-run scenario 2023–2100

The [longrun-scenario workflow](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402614000) is preparing its data and then will run:

- full BayesTFR R-package MCMC and posterior trajectories through 2100, including phase diagnostics;
- the representative-agent ABM through 2100 with WPP2024 Medium future female mortality;
- published NeuralTFR 2023 direct forecast only through 2038.

All-three-method comparison stops at 2038. From 2039 to 2100 only ABM and BayesTFR scenario paths are shown; NeuralTFR is not silently extrapolated. The current run is https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402614000. Its latest observed step is WPP single-age panel construction; no completed 2100 posterior is published yet.

## Evaluation limits

Historical inputs use current WPP2024 and current empirical-TFR data vintages. Cutting observations at an origin prevents future-year value leakage, but does not recreate exact statistical revisions available to forecasters in 1995, 2000 or 2006; this is not a strict real-time vintage backtest.

Five countries are not representative of the global country distribution. A full-country common-cohort backtest has been launched at https://github.com/ovodilen/FertilityForecastLab/actions/runs/52402622035; its global scores are not available yet. Behavioural calibration against individual survey data is still needed before claiming parity with NeuralTFR or BayesTFR.

See [STATUS.md](STATUS.md), [docs/model_specification.md](docs/model_specification.md), [docs/evaluation_protocol.md](docs/evaluation_protocol.md) and [docs/long_run_scenario.md](docs/long_run_scenario.md).

## Sources and licences

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to provider terms; see LICENSE and docs/data_sources.md.
