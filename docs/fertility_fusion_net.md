# FertilityFusionNet: architecture, training and validation

## Status

This is the project's own neural fertility forecasting architecture. It is not a reproduction of NeuralTFR. The code defines a four-branch encoder, a horizon-conditioned five-quantile decoder, and a matched ablation without the cohort branch.

Model weights are produced by a reproducible training run. They are not considered validated merely because the architecture or training script passes unit tests.

## Architecture

### 1. Age-profile encoder

The model receives a 101-age sequence with four channels:

1. female ASFR by single age (15–49; outside this range is missing);
2. female age-specific probability of death qx (0–100);
3. ASFR availability mask;
4. qx availability mask.

A small 1D convolutional network extracts the age-shape representation. Adaptive pooling retains eight ordered age segments before projection, so the encoder preserves coarse peak location and schedule breadth instead of averaging the whole age axis into one scalar-like summary.

### 2. Population-pyramid encoder

Five-year female, male and both-sex population counts and population shares are provided as an ordered set of age-band features. Counts are log1p-transformed. A separate MLP maps the pyramid into a 64-dimensional representation.

### 3. Country and social-context encoder

This branch receives the WDI/WPP country-year predictors, lagged target proxies, empirical TFR history, and age-profile summary features. Missing values are imputed using medians fit on the training partition only; values are robust-scaled using the training IQR. Missingness indicators are concatenated to the scaled values. A separate MLP forms the context representation.

### 4. Cohort/Lexis encoder

The long-form cohort stream contains up to 35 birth cohorts aged 15–49 at the feature cutoff and 11 annual time steps (10-year lookback including the cutoff year). Each time step describes the same birth cohort using:

- cohort population by sex;
- ASFR and female qx at the cohort's age in that year;
- female person-year exposure;
- estimated births by maternal age;
- age and distance from the cutoff.

A GRU encodes each cohort trajectory through time. An attention layer then pools the cohort representations. Missing steps and missing features have explicit masks. Scaling parameters are fit only on training-origin sequences.

### Fusion and forecast decoder

The four 64-dimensional representations are concatenated and fused through an MLP. A learned embedding for each lead year (1–15) is added before decoding. The decoder emits five ordered quantiles for the *change* in TFR:

`delta_TFR(h) = TFR(origin + h) - latest_observed_TFR_at_origin`.

The latest empirical TFR is the last value available at the feature cutoff. The trainer adds that persistence level to each residual quantile and clips the reconstructed TFR at zero. Thus a zero residual is exactly the last-observed-TFR baseline, not an arbitrary level prediction. The quantile head uses an unconstrained median residual and positive softplus increments below/above it to enforce non-crossing residual quantiles; adding the common persistence level and clipping preserves their order and guarantees nonnegative TFR forecasts. If no empirical TFR is available at the cutoff, the baseline defaults to zero and the model predicts the level for that example; missingness remains present in the context branch.

The loss is the masked, country-balanced sum of quantile pinball losses in residual space. Early stopping selects the best validation residual pinball loss. Test metrics are calculated after reconstructing absolute TFR forecasts and are compared with the persistence baseline on exactly the same rows.

After training, a horizon-wise split-conformal adjustment is fitted from the validation partition only. For each lead, it computes nonconformity scores for the 80% and 95% intervals and widens the lower/upper bounds by the corresponding finite-sample quantile. The median forecast is unchanged. The adjustments are stored in the checkpoint and model manifest; test labels are never used to fit them. This is marginal calibration under an exchangeability assumption, not a guarantee under temporal or country distribution shift, so coverage is still reported on both untouched test partitions.

This first version forecasts period TFR changes directly. It does not yet predict ASFR curves as a coupled decoder or impose the identity `TFR = sum(ASFR by age)` on the final forecast.

## Training protocol

Default temporal boundaries:

| Partition | Target years | Forecast-origin years | Use |
|---|---:|---:|---|
| Train | through 1990 | 1980–1989 in the current data panel | Fit weights and all preprocessing |
| Validation | 1991–2005 | 1990–2004 | Early stopping and model selection |
| Temporal test | 2006 onward | 2005 onward | Final later-period evaluation |
| Country-held-out test | 2006 onward | 2005 onward | Generalization to 20% of ISO3 areas never used for fit or validation |

Because every horizon is positive, validation origins end in 2004 and do not overlap temporal-test origins starting in 2005. The 15-year horizon receives validation examples from origin 1990 / target 2005; shorter horizons have progressively broader validation-origin coverage. Country-held-out areas are excluded entirely from training and validation; their historical inputs are still available at each forecast cutoff, as they would be in a real deployment.

All transformations that learn parameters (imputation medians, robust scales) are fitted using training origins only. The validation partition is used for early stopping. The test partitions are not used for model selection.

The current data are annual retrospective estimates from the latest WPP2024 vintage and current WDI API vintage, not archived real-time releases. Temporal splits prevent target-year look-ahead but do not fully remove retrospective-vintage information leakage. The result is a time-split retrospective benchmark, not a fully vintage-frozen historical forecast experiment.

## Required baselines and ablation

The training workflow runs two models with the same seed, data, temporal partitions and country holdout:

- **FertilityFusionNet:** all four encoder branches;
- **FertilityFusionNet-static-only:** the same model with the cohort encoder disabled.

The evaluation also scores a last-observed-TFR persistence baseline. This measures whether the network adds predictive value over simply carrying forward the latest TFR. Metrics are reported by forecast horizon and split:

- MAE, country-macro MAE and RMSE;
- sMAPE;
- MAE/RMSE of the last-observed-TFR baseline;
- 80% and 95% interval coverage and interval score after validation-only split-conformal widening;
- pinball loss at all five quantiles.

The cohort branch is useful only if it improves held-out performance against the static-only model. The residual formulation provides persistence as an explicit zero-change reference, so the full model must also improve on that baseline on comparable rows. Its additional complexity is not justified by architecture alone.

## Reproduce training

First build/download the model-ready panel using the instructions in training_panel.md, or run the Build FFN training panel workflow. Then:

~~~bash
python -m pip install -e ".[dev,training]"

python scripts/train_fertility_fusion_net.py \
  --panel-dir data/training \
  --output-dir models/fertility-fusion-net/full \
  --train-target-end-year 1990 \
  --validation-target-end-year 2005 \
  --validation-origin-start-year 1990 \
  --test-origin-start-year 2005 \
  --epochs 30 \
  --batch-size 128 \
  --patience 6

python scripts/train_fertility_fusion_net.py \
  --panel-dir data/training \
  --output-dir models/fertility-fusion-net/static-only \
  --train-target-end-year 1990 \
  --validation-target-end-year 2005 \
  --validation-origin-start-year 1990 \
  --test-origin-start-year 2005 \
  --epochs 30 \
  --batch-size 128 \
  --patience 6 \
  --static-only
~~~

Each output directory receives:

- fertility_fusion_net.pt — weights, model config, feature names and fitted scalers;
- ffn_training_history.csv — train and validation loss by epoch;
- ffn_test_forecasts.csv — held-out forecast quantiles and persistence baseline;
- ffn_test_metrics_by_horizon.csv — metrics by test split and lead;
- ffn_model_manifest.json — input hashes, data split, held-out countries, training config and weight checksum.

The weights are intended to be committed to models/fertility-fusion-net/ after the first validated training run. Panel binaries and licensed source data remain build artifacts and are not committed.

## Uncertainty of the test comparison

The training workflow runs a paired country-cluster bootstrap (5,000 replicates, fixed seed) over the held-out forecast files. A country and all its forecast origins/horizons are sampled together, so overlapping horizons are not incorrectly treated as independent clusters. It reports percentile 95% confidence intervals for:

- full FFN minus last-observed-TFR persistence;
- static-only FFN minus persistence;
- full FFN minus static-only FFN.

Both row-weighted MAE differences and country-macro MAE differences are reported. Negative differences favour the first model. A confidence interval crossing zero is not evidence of a reliable improvement.

The workflow also reports a country-coverage routing diagnostic: full FFN for countries represented in the training split and static-only as a fallback for entirely unseen countries. This is a validation of a deployment hypothesis, not an automatic production router; an inference component must use the model manifest's training-country coverage before applying such a policy.

## Limitations of the first version

- Country-year social predictors are sparse; missingness is surfaced, not silently imputed from future years.
- The model uses the latest WPP/WDI retrospective vintage, not frozen historical releases.
- WPP age-specific ASFR and empirical TFR targets are separate sources and are not guaranteed to be identical; they are aligned by country/origin/cutoff and the source is preserved.
- The cohort stream describes population size and fertility/mortality schedules for each birth cohort but has no individual parity/progression state.
- The first model predicts period TFR, not completed cohort fertility and not separate tempo/quantum components.
- Validation-only split-conformal widening improves marginal interval calibration under exchangeability, but temporal drift and country shift can still cause undercoverage. Calibration must be judged on the held-out time and country tests.
- No training result should be treated as an improvement until it beats the persistence baseline and is compared with the matched static-only ablation.
