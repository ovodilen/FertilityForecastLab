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

GitHub Actions runs the unit tests on pushes and pull requests. The current suite has **22 passing tests**.

## Data pipeline

The WPP2024 single-age panel supplies ASFR, female population exposure and female mortality schedules. The downloader resolves file paths from the UN catalogue, verifies HTTP byte counts and records SHA-256 hashes. It also retrieves the **19 January 2026 Togo interim update** and applies the revised population-exposure rows. The UN release note says fertility and mortality rates were unchanged in that update. See the [official WPP release note](https://population.un.org/wpp/assets/Files/WPP2024_Release-Note-rev1.pdf).

```bash
python scripts/download_wpp.py --out data/raw/wpp2024
python scripts/prepare_wpp.py --input data/raw/wpp2024
```

The WPP ASFR age profile is scaled to the annual median observed TFR from the same empirical panel used for the comparator models. Only information available on or before a forecast origin enters a historical backtest. The WPP age shape is retained, while the aggregate observed TFR level is harmonized across sources.

NeuralTFR is kept as an external dependency, not copied or relicensed:

```bash
git clone https://github.com/FaMori/NeuralTFR.git external/NeuralTFR
git -C external/NeuralTFR checkout 376fb7611a368f9e79d739a36612981cc35e77d7
```

## ABM v0.2: representative-agent events

The current ABM treats each representative woman as a weighted micro-agent. Birth and survival events are sampled by the integer count of representative agents, and the number of real women represented by each one is stored separately as its expansion weight. Identical states are compressed only when their per-agent weights also match. This corrects the former implementation, which sampled births over the expanded real-population weight and therefore suppressed simulation uncertainty.

The current implementation still uses explicit latent priors for education, income, housing and reproductive behaviour. It is not the original authors' simulator and has not yet been calibrated against harmonized individual survey microdata. Its intervals cover stochastic agent events conditional on fixed priors and model structure, not the full uncertainty of a demographic projection.

## Historical backtest

The first WPP2024 historical pilot completed on the **previous aggregate-population ABM implementation (v0.1)**. Its report is retained as a historical baseline for audit, but its ABM metrics and intervals are superseded by the representative-agent v0.2 rerun now in progress. Do not use the v0.1 ABM scores as the current model result.

- Previous v0.1 run and artifact: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52398495364
- Current v0.2 rerun: https://github.com/ovodilen/FertilityForecastLab/actions/runs/52399974797

The design remains a 15-year backtest at origins 1995, 2000 and 2006. The ABM diagnostic cohort is CHN, IND, NGA, RUS and USA; NeuralTFR and BayesTFR recorded upstream outputs are used as comparators. Scores are computed on the identical intersection of country-origin-year cells, with country-level bootstrap and Holm adjustment.

The old baseline report is marked as superseded in [the pilot report](reports/pilot/first-five-country-results.md). A new report will replace its ABM conclusions when the v0.2 rerun completes.

## Long-run scenario 2023–2100

The [longrun-scenario GitHub Actions workflow](https://github.com/ovodilen/FertilityForecastLab/actions/workflows/longrun-scenario.yml) runs:

- full BayesTFR MCMC and posterior trajectories through 2100, using the official R package, WPP2024 data and convergence diagnostics;
- the representative-agent ABM through 2100 with WPP2024 Medium future female mortality;
- the published ten-seed NeuralTFR direct forecast from 2023 to 2038 only.

Direct comparison of all three methods stops at 2038. From 2039 to 2100 only ABM and BayesTFR scenario paths are shown; NeuralTFR is not silently extrapolated. See [the long-run scenario protocol](docs/long_run_scenario.md).

## Evaluation limits

Historical inputs use the current WPP2024 and current empirical-TFR data vintages. This excludes future-year observations but does not reproduce the precise statistical revisions available to forecasters in 1995, 2000 or 2006. It is not yet a strict real-time vintage backtest.

The ABM does not yet include male/couple matching, detailed kinship networks, migration or endogenous socio-economic transitions. NeuralTFR and BayesTFR are imported as recorded upstream forecasts in the historical pilot; the long-run scenario runs BayesTFR anew.

See [STATUS.md](STATUS.md), [docs/model_specification.md](docs/model_specification.md), [docs/evaluation_protocol.md](docs/evaluation_protocol.md) and [docs/long_run_scenario.md](docs/long_run_scenario.md).

## Sources

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. https://doi.org/10.31857/S0869587323010048
- NeuralTFR: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR: https://cran.r-project.org/package=bayesTFR

## Licences

Project-authored software is MIT-licensed. NeuralTFR is referenced as an external Apache-2.0 dependency; its upstream code is not copied into this repository. WPP data and other third-party datasets remain subject to their own provider terms. See LICENSE and docs/data_sources.md.
