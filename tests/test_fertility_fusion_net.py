from __future__ import annotations

import pytest

torch = pytest.importorskip("torch")

from fertility_lab.fertility_fusion_net import (
    COHORT_INPUT_FIELDS,
    QUANTILES,
    FertilityFusionNet,
    quantile_pinball_loss,
    split_static_feature_groups,
)


def test_static_feature_groups_are_exhaustive_and_disjoint():
    names = [
        "wpp_asfr_age_015",
        "wpp_female_qx_age_000",
        "wpp_pyramid_female_share__00_04",
        "predictor__world_bank_wdi__gdp",
        "empirical_tfr_lag_1y",
    ]
    groups = split_static_feature_groups(names)
    assert groups["profile"] == [0, 1]
    assert groups["pyramid"] == [2]
    assert groups["context"] == [3, 4]
    all_indices = groups["profile"] + groups["pyramid"] + groups["context"]
    assert sorted(all_indices) == list(range(len(names)))
    assert len(set(all_indices)) == len(names)


def _inputs(batch=2):
    return (
        torch.randn(batch, 101, 4),
        torch.randn(batch, 18),
        torch.randn(batch, 24),
        torch.randn(batch, 35, 11, 2 * len(COHORT_INPUT_FIELDS) + 1),
        torch.tensor(
            [[True] * 35, [False] * 35][:batch],
            dtype=torch.bool,
        ),
    )


def test_full_fusion_model_outputs_ordered_five_quantiles_for_all_horizons():
    model = FertilityFusionNet(
        pyramid_input_dim=18,
        context_input_dim=24,
        horizon_count=15,
    )
    inputs = _inputs()
    predictions = model(*inputs)
    assert predictions.shape == (2, 15, len(QUANTILES))
    assert torch.isfinite(predictions).all()
    assert torch.all(predictions[..., 0] <= predictions[..., 1])
    assert torch.all(predictions[..., 1] <= predictions[..., 2])
    assert torch.all(predictions[..., 2] <= predictions[..., 3])
    assert torch.all(predictions[..., 3] <= predictions[..., 4])


def test_static_only_ablation_does_not_require_cohort_encoder():
    model = FertilityFusionNet(
        pyramid_input_dim=18,
        context_input_dim=24,
        horizon_count=15,
        use_cohort=False,
    )
    inputs = _inputs()
    predictions = model(*inputs)
    assert predictions.shape == (2, 15, 5)
    assert torch.isfinite(predictions).all()
    assert model.cohort_encoder is None


def test_masked_quantile_loss_ignores_missing_targets_and_backpropagates():
    model = FertilityFusionNet(
        pyramid_input_dim=18,
        context_input_dim=24,
        horizon_count=15,
    )
    predictions = model(*_inputs())
    targets = torch.full((2, 15), 2.0)
    mask = torch.zeros((2, 15), dtype=torch.bool)
    mask[0, :4] = True
    mask[1, 3:7] = True
    weights = mask.float()
    loss = quantile_pinball_loss(predictions, targets, mask, weights)
    assert torch.isfinite(loss)
    loss.backward()
    assert any(parameter.grad is not None for parameter in model.parameters())


def test_quantile_loss_rejects_empty_observation_mask():
    predictions = torch.zeros((2, 15, 5))
    targets = torch.zeros((2, 15))
    mask = torch.zeros((2, 15), dtype=torch.bool)
    with pytest.raises(ValueError, match="no observed target"):
        quantile_pinball_loss(predictions, targets, mask)
