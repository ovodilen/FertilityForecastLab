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
    baseline = torch.tensor([1.7, 2.1]).view(2, 1, 1)
    forecasts = torch.clamp(predictions + baseline, min=0.0)
    assert torch.all(forecasts >= 0)
    assert torch.all(forecasts[..., 0] <= forecasts[..., 1])
    assert torch.all(forecasts[..., 3] <= forecasts[..., 4])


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
    assert model.cohort_encoder is not None
    assert model.use_cohort is False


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



def test_full_and_static_ablation_share_initial_weights_for_common_branches():
    torch.manual_seed(321)
    full = FertilityFusionNet(pyramid_input_dim=18, context_input_dim=24, horizon_count=15)
    torch.manual_seed(321)
    static = FertilityFusionNet(
        pyramid_input_dim=18,
        context_input_dim=24,
        horizon_count=15,
        use_cohort=False,
    )
    for module_name in (
        "profile_encoder",
        "pyramid_encoder",
        "context_encoder",
        "cohort_encoder",
        "fusion",
        "horizon_embedding",
        "decoder",
    ):
        full_state = getattr(full, module_name).state_dict()
        static_state = getattr(static, module_name).state_dict()
        assert full_state.keys() == static_state.keys()
        for name in full_state:
            assert torch.equal(full_state[name], static_state[name])
