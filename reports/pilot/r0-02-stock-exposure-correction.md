# ABM R0-02 correction — controlled before/after comparison

**Purpose:** assess the effect of replacing WPP female person-year exposure with WPP female population stocks for ABM initialization, while keeping observed outcomes and external forecast references unchanged.

## Run provenance

| Item | Pre-correction | Stock-based correction |
|---|---|---|
| GitHub run | [52615346421](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421) | [53055992106](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106) |
| Artifact | [18185735741](https://github.com/ovodilen/FertilityForecastLab/actions/runs/52615346421/artifacts/18185735741) | [18366354553](https://github.com/ovodilen/FertilityForecastLab/actions/runs/53055992106/artifacts/18366354553) |
| Code revision | `fb936c1da62bc18fefa5e77917b2a91f0d677340` | `19585ace329e893fd182121d413776a4d7ce496b` |
| ABM settings | 10 replicates; 32 representatives per age | 10 replicates; 32 representatives per age |
| Forecast origins | 1995, 2000, 2006 | 1995, 2000, 2006 |
| Horizon | 15 years | 15 years |

The paired comparison is restricted to the exact same **225 observed country-origin-year cells** for CHN, IND, NGA, RUS and USA. The empirical target panel hash is identical in both runs. The NeuralTFR and BayesTFR upstream source hashes are also identical. The WPP panel hash changes because the corrected panel now includes the separate female population-stock column.

Input and forecast hashes are recorded in `r0-02-stock-exposure-comparison/comparison_manifest.json`.

## Pooled scores on the exact common cohort

Lower is better for MAE, RMSE, sMAPE and Winkler interval scores. Coverage should be close to the nominal 80% and 95%.

| Metric | Pre-correction | Stock-based | Change (new − old) |
|---|---:|---:|---:|
| MAE | 0.282842 | 0.286600 | +0.003759 |
| RMSE | 0.354935 | 0.359338 | +0.004403 |
| sMAPE | 13.8379% | 13.8879% | +0.0500 pp |
| Bias | −0.065293 | −0.061311 | +0.003982 |
| 80% coverage | 50.67% | 50.67% | 0.00 pp |
| 95% coverage | 63.11% | 64.89% | +1.78 pp |
| Winkler 80 | 1.546259 | 1.520965 | −0.025294 |
| Winkler 95 | 3.567621 | 3.467900 | −0.099721 |
| Pinball 50 | 0.141421 | 0.143300 | +0.001879 |

**Interpretation:** point accuracy became slightly worse in this five-country pilot. Interval scores improved modestly, but coverage remains severely below nominal levels: 50.7% against 80%, and 64.9% against 95%. This is not a performance win. The correction fixes a demographic input-unit error; a scientifically correct model need not improve every metric after a correction.

## Results by forecast origin

| Origin | Version | MAE | RMSE | 95% coverage |
|---:|---|---:|---:|---:|
| 1995 | Pre-correction | 0.209583 | 0.259168 | 78.67% |
| 1995 | Stock-based | 0.214434 | 0.268342 | 80.00% |
| 2000 | Pre-correction | 0.327430 | 0.415518 | 53.33% |
| 2000 | Stock-based | 0.337488 | 0.420742 | 54.67% |
| 2006 | Pre-correction | 0.311511 | 0.371637 | 57.33% |
| 2006 | Stock-based | 0.307879 | 0.371942 | 60.00% |

## Country-level paired MAE

| ISO3 | Pre-correction | Stock-based | Change |
|---|---:|---:|---:|
| CHN | 0.232061 | 0.233011 | +0.000950 |
| IND | 0.292757 | 0.305606 | +0.012849 |
| NGA | 0.379914 | 0.390300 | +0.010386 |
| RUS | 0.339378 | 0.335485 | −0.003894 |
| USA | 0.170097 | 0.168601 | −0.001497 |

The mean country-macro MAE change is **+0.003759 TFR**. A 200,000-replicate percentile bootstrap sampling whole countries gives a 95% interval of **[−0.001966; +0.009487]** and a bootstrap probability of lower MAE for the new version of **10.7%**. The interval includes zero and has only five independent country clusters; this result is exploratory and underpowered.

## What this establishes — and what it does not

Established:
- ABM initial female stocks now come from WPP single-age population counts, not person-year exposure.
- Simulated person-years are kept separate and approximated from the stock and age-specific `qx` using `stock × (1 − qx/2)`.
- The same observed country-year targets and the same recorded NeuralTFR/BayesTFR forecast inputs were used in both pilot runs.
- The corrected implementation is covered by stock/exposure regression tests and fail-closed input validation.

Not established:
- The correction has not improved point accuracy on this pilot.
- ABM interval calibration is still unacceptable.
- The midpoint-mortality exposure approximation assumes deaths uniformly distributed within the annual step and omits migration and other within-year stock changes.
- Weighted-representative event variance, parity initialization, behavioural priors and structural uncertainty remain open under R0-03/R0-04.
- Five countries are not sufficient for a global conclusion.
- The full 237-area 2100 scenario and full-country historical backtest must complete and be inspected before R0-02 can pass its scientific acceptance gate.

## Reproduction

Download the two Actions artifacts linked above and extract their `forecasts/abm_backtest.csv` files. Then run:

```bash
python scripts/compare_abm_forecast_versions.py \
  --old-forecasts old/forecasts/abm_backtest.csv \
  --new-forecasts new/forecasts/abm_backtest.csv \
  --observed new/data/processed/empirical_tfr.csv \
  --out-dir reports/pilot/r0-02-stock-exposure-comparison \
  --old-run-id 52615346421 \
  --new-run-id 53055992106 \
  --old-revision fb936c1da62bc18fefa5e77917b2a91f0d677340 \
  --new-revision 19585ace329e893fd182121d413776a4d7ce496b \
  --bootstrap-replicates 200000 \
  --seed 20270101
```

The comparison script computes the common intersection before scoring and bootstraps whole countries rather than individual country-year rows.
