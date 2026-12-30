"""Multi-stream neural fertility forecaster (FertilityFusionNet)."""
from __future__ import annotations

from collections.abc import Sequence

import torch
import torch.nn.functional as F
from torch import nn

QUANTILES = (0.025, 0.10, 0.50, 0.90, 0.975)
ASFR_AGE_FEATURES = tuple(f"wpp_asfr_age_{age:03d}" for age in range(15, 50))
QX_AGE_FEATURES = tuple(f"wpp_female_qx_age_{age:03d}" for age in range(101))
COHORT_INPUT_FIELDS = (
    "age_at_feature_year",
    "years_before_feature_year",
    "age_at_source_year",
    "log_population_female",
    "log_population_male",
    "log_population_both",
    "female_share_of_cohort",
    "female_to_male_ratio",
    "asfr_female",
    "female_qx",
    "log_female_exposure",
    "log_births_age_female",
)


def split_static_feature_groups(feature_names: Sequence[str]) -> dict[str, list[int]]:
    """Partition wide-panel fields into age profile, pyramid and country context."""
    profile_prefixes = (
        "wpp_asfr_age_",
        "wpp_female_qx_age_",
    )
    pyramid_prefixes = ("wpp_pyramid_",)
    groups = {"profile": [], "pyramid": [], "context": []}
    for index, name in enumerate(feature_names):
        if name.startswith(profile_prefixes):
            groups["profile"].append(index)
        elif name.startswith(pyramid_prefixes):
            groups["pyramid"].append(index)
        else:
            groups["context"].append(index)
    if not groups["profile"] or not groups["pyramid"] or not groups["context"]:
        raise ValueError(f"Static feature groups must all be non-empty: {groups}")
    return groups


def quantile_pinball_loss(
    predictions: torch.Tensor,
    targets: torch.Tensor,
    mask: torch.Tensor,
    weights: torch.Tensor | None = None,
) -> torch.Tensor:
    """Masked five-quantile pinball loss over country/origin/horizon labels."""
    if predictions.ndim != 3 or predictions.shape[-1] != len(QUANTILES):
        raise ValueError("predictions must have shape [batch, horizons, 5]")
    if targets.shape != predictions.shape[:2] or mask.shape != targets.shape:
        raise ValueError("targets and mask must have shape [batch, horizons]")
    quantiles = predictions.new_tensor(QUANTILES).view(1, 1, -1)
    error = targets.unsqueeze(-1) - predictions
    loss = torch.maximum(quantiles * error, (quantiles - 1.0) * error)
    effective = mask.to(dtype=predictions.dtype)
    if weights is not None:
        if weights.shape != targets.shape:
            raise ValueError("weights must have shape [batch, horizons]")
        effective = effective * weights.to(dtype=predictions.dtype)
    denominator = effective.sum() * len(QUANTILES)
    if denominator.item() <= 0:
        raise ValueError("batch contains no observed target values")
    return (loss * effective.unsqueeze(-1)).sum() / denominator


class _DenseEncoder(nn.Module):
    def __init__(self, input_dim: int, output_dim: int = 64, dropout: float = 0.15):
        super().__init__()
        hidden = max(64, min(256, input_dim))
        self.network = nn.Sequential(
            nn.Linear(input_dim, hidden),
            nn.LayerNorm(hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, output_dim),
            nn.GELU(),
        )

    def forward(self, values: torch.Tensor) -> torch.Tensor:
        return self.network(values)


class _AgeProfileEncoder(nn.Module):
    """1D convolution over age, with ASFR/qx values and observation masks."""
    def __init__(self, output_dim: int = 64, dropout: float = 0.15):
        super().__init__()
        self.convolutions = nn.Sequential(
            nn.Conv1d(4, 32, kernel_size=5, padding=2),
            nn.GELU(),
            nn.Conv1d(32, 48, kernel_size=3, padding=1),
            nn.GELU(),
            nn.Conv1d(48, 64, kernel_size=3, padding=1),
            nn.GELU(),
            nn.AdaptiveAvgPool1d(8),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(64 * 8, output_dim),
            nn.GELU(),
        )

    def forward(self, profile: torch.Tensor) -> torch.Tensor:
        if profile.ndim != 3 or profile.shape[1:] != (101, 4):
            raise ValueError("age profile input must have shape [batch, 101, 4]")
        return self.convolutions(profile.transpose(1, 2))


class _CohortSequenceEncoder(nn.Module):
    """GRU per birth cohort, followed by attention across cohorts."""
    def __init__(
        self,
        input_dim: int = 2 * len(COHORT_INPUT_FIELDS) + 1,
        hidden_dim: int = 48,
        output_dim: int = 64,
        dropout: float = 0.15,
    ):
        super().__init__()
        self.gru = nn.GRU(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=1,
            batch_first=True,
        )
        self.attention = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.Tanh(),
            nn.Linear(hidden_dim // 2, 1, bias=False),
        )
        self.project = nn.Sequential(
            nn.Linear(hidden_dim, output_dim),
            nn.LayerNorm(output_dim),
            nn.GELU(),
            nn.Dropout(dropout),
        )

    def forward(
        self,
        sequences: torch.Tensor,
        cohort_mask: torch.Tensor,
    ) -> torch.Tensor:
        if sequences.ndim != 4:
            raise ValueError("cohort sequences must have shape [batch, cohorts, steps, fields]")
        batch, cohorts, steps, fields = sequences.shape
        if cohort_mask.shape != (batch, cohorts):
            raise ValueError("cohort mask must have shape [batch, cohorts]")
        _, hidden = self.gru(sequences.reshape(batch * cohorts, steps, fields))
        encoded = hidden[-1].reshape(batch, cohorts, -1)
        scores = self.attention(encoded).squeeze(-1)
        valid = cohort_mask.bool()
        scores = scores.masked_fill(~valid, -1e9)
        weights = torch.softmax(scores, dim=1)
        pooled = torch.sum(encoded * weights.unsqueeze(-1), dim=1)
        pooled = torch.where(valid.any(dim=1, keepdim=True), pooled, torch.zeros_like(pooled))
        return self.project(pooled)


class FertilityFusionNet(nn.Module):
    """Fuse age profile, age pyramid, country context and cohort histories.

    Inputs:
      profile: [batch, 101 ages, 4 channels] (ASFR, qx and their masks)
      pyramid/context: standardized values concatenated with missingness masks
      cohorts: [batch, 35 cohorts, 11 annual steps, 25 fields]
      cohort_mask: [batch, 35]
    Output:
      [batch, 15 horizons, 5 quantiles] of TFR changes relative to the
      latest observed TFR available at the forecast origin.
    """
    def __init__(
        self,
        *,
        pyramid_input_dim: int,
        context_input_dim: int,
        horizon_count: int = 15,
        cohort_input_dim: int = 2 * len(COHORT_INPUT_FIELDS) + 1,
        branch_dim: int = 64,
        dropout: float = 0.15,
        use_cohort: bool = True,
    ):
        super().__init__()
        if min(pyramid_input_dim, context_input_dim, horizon_count) <= 0:
            raise ValueError("pyramid, context and horizon dimensions must be positive")
        self.horizon_count = horizon_count
        self.branch_dim = branch_dim
        self.use_cohort = bool(use_cohort)
        self.profile_encoder = _AgeProfileEncoder(branch_dim, dropout)
        self.pyramid_encoder = _DenseEncoder(pyramid_input_dim, branch_dim, dropout)
        self.context_encoder = _DenseEncoder(context_input_dim, branch_dim, dropout)
        # Instantiate the cohort branch in both full and ablation models so
        # all shared layers receive identical initial weights under the same seed.
        self.cohort_encoder = _CohortSequenceEncoder(
            cohort_input_dim, hidden_dim=48, output_dim=branch_dim, dropout=dropout
        )
        self.fusion = nn.Sequential(
            nn.Linear(branch_dim * 4, 160),
            nn.LayerNorm(160),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(160, 96),
            nn.GELU(),
        )
        self.horizon_embedding = nn.Embedding(horizon_count, 16)
        self.decoder = nn.Sequential(
            nn.Linear(112, 64),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(64, len(QUANTILES)),
        )

    def forward(
        self,
        profile: torch.Tensor,
        pyramid: torch.Tensor,
        context: torch.Tensor,
        cohort_sequences: torch.Tensor,
        cohort_mask: torch.Tensor,
    ) -> torch.Tensor:
        cohort_features = (
            self.cohort_encoder(cohort_sequences, cohort_mask)
            if self.use_cohort
            else profile.new_zeros((profile.shape[0], self.branch_dim))
        )
        encoded = torch.cat(
            [
                self.profile_encoder(profile),
                self.pyramid_encoder(pyramid),
                self.context_encoder(context),
                cohort_features,
            ],
            dim=1,
        )
        fused = self.fusion(encoded)
        batch = fused.shape[0]
        horizon_ids = torch.arange(self.horizon_count, device=fused.device)
        horizon = self.horizon_embedding(horizon_ids).unsqueeze(0).expand(batch, -1, -1)
        base = fused.unsqueeze(1).expand(-1, self.horizon_count, -1)
        raw = self.decoder(torch.cat([base, horizon], dim=-1))
        median = raw[..., 0]
        q10 = median - F.softplus(raw[..., 1])
        q90 = median + F.softplus(raw[..., 2])
        q025 = q10 - F.softplus(raw[..., 3])
        q975 = q90 + F.softplus(raw[..., 4])
        return torch.stack([q025, q10, median, q90, q975], dim=-1)
