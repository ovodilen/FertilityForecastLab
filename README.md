# Fertility Forecast Lab

**A reproducible research framework for comparing three approaches to long-run fertility forecasting.**

This repository contains a research implementation of:

1. **Agent-based fertility microsimulation**, reconstructed from the high-level design published by Makarov et al. (2023), not a copy of the authors' original simulator.
2. **NeuralTFR**, the published GRU encoder-decoder model: https://github.com/FaMori/NeuralTFR
3. **BayesTFR**, the Bayesian hierarchical fertility projection method used in the UN population-projection framework.

## Source bundle

The first source release is packaged in [FertilityForecastLab-0.1.0.tar.gz](https://github.com/ovodilen/FertilityForecastLab/raw/main/releases/FertilityForecastLab-0.1.0.tar.gz). It contains the complete Python/R source tree, documentation, tests, configuration, CI workflow and SHA-256 manifest.

Extract it with:

```bash
tar -xzf FertilityForecastLab-0.1.0.tar.gz
cd FertilityForecastLab
pip install -e ".[dev]"
python -m pytest
```

## Current verification

- 16 Python unit tests pass.
- 12 command-line help smoke tests pass.
- Full WPP data ingestion, NeuralTFR re-fitting, BayesTFR MCMC and global ABM backtests have **not** yet been run in this build environment.
- No claim is made that the reconstructed ABM already matches or outperforms NeuralTFR.

See [STATUS.md](STATUS.md), [FILE_MANIFEST.sha256](FILE_MANIFEST.sha256) and the bundled docs/ directory.

## Scientific scope and limitations

The article by Makarov et al. describes heterogeneous agents, reproductive behaviour, housing, education, income, family links, births, mortality and international migration. It does not publish the complete birth-probability equations, fitted parameters, initial micro-population or original source code. This project therefore makes the reconstruction assumptions explicit; it must not be presented as the original digital twin.

The primary model-skill comparison is a common 15-year rolling-origin backtest. The published NeuralTFR has a 15-year forecast horizon; any extrapolation beyond that is a separate experiment, not a validated NeuralTFR forecast to 2100.

## Sources

- Makarov et al. (2023), “Долгосрочное демографическое прогнозирование”, *Вестник Российской академии наук*, 93(1), 21–35. DOI: https://doi.org/10.31857/S0869587323010048
- NeuralTFR source repository and paper implementation: https://github.com/FaMori/NeuralTFR
- UN World Population Prospects: https://population.un.org/wpp/
- BayesTFR R package: https://cran.r-project.org/package=bayesTFR

## License

The original project code in this source bundle is released under the MIT License. Third-party code and data remain subject to their own licences and terms; NeuralTFR is referenced as an external dependency and is not copied into this repository.
