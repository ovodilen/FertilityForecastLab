#!/usr/bin/env python3
"""Compare Russian ABM variants using native and level-matched fertility inputs."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

AGES = range(15, 50)
YEARS = list(range(2024, 2037))


def read_forecast(path: Path, label: str, expected_source: str) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {
        "iso3", "origin", "year", "replicates", "tfr_calibration_source",
        "median", "mean", "q025", "q10", "q90", "q975",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{path} lacks columns: {sorted(missing)}")
    if set(frame["iso3"].astype(str)) != {"RUS"}:
        raise ValueError(f"{path} must contain Russia only")
    if set(frame["origin"].astype(int)) != {2023}:
        raise ValueError(f"{path} must use forecast origin 2023")
    if sorted(frame["year"].astype(int).tolist()) != YEARS:
        raise ValueError(f"{path} must contain each forecast year 2024–2036 exactly once")
    if set(frame["replicates"].astype(int)) != {200}:
        raise ValueError(f"{path} must contain 200 replicates")
    sources = set(frame["tfr_calibration_source"].astype(str))
    if sources != {expected_source}:
        raise ValueError(f"{label} used unexpected fertility source: {sorted(sources)}")
    frame = frame.sort_values("year").set_index("year")
    return frame[["median", "mean", "q025", "q10", "q90", "q975"]].rename(
        columns=lambda column: f"{label}_{column}"
    )


def abm_semantics_description(
    event_semantics: str,
    initial_state_policy: str,
    prototype_count: int,
) -> str:
    """Describe the event unit and conditioning state used by this report."""
    if event_semantics == "person-count":
        events = (
            "Birth and survival events are binomial draws over the integer number "
            "of real women in each compressed latent-state group; no event is "
            "multiplied by a synthetic representative weight."
        )
    else:
        events = (
            "Birth and survival events are sampled at weighted-representative level; "
            "these legacy intervals depend on the representative event mechanism."
        )

    if initial_state_policy == "fixed-country-origin":
        state = (
            "The latent-state population is sampled once for Russia at origin 2023 "
            "and reused across all process replicates. Intervals are conditional on "
            "that one sampled state and exclude uncertainty in its composition."
        )
    else:
        state = (
            "The latent-state population is resampled within each process replicate; "
            "intervals mix event-process and initial-state sampling variation."
        )

    return (
        f"Each age uses {prototype_count} latent-state prototypes. "
        f"{events} {state}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--legacy-wpp-forecast", type=Path, required=True)
    parser.add_argument("--native-wpp-forecast", type=Path, required=True)
    parser.add_argument("--hse-forecast", type=Path, required=True)
    parser.add_argument("--hse-matched-forecast", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--observed-tfr", type=Path, required=True)
    parser.add_argument("--hse-asfr", type=Path, required=True)
    parser.add_argument("--hse-matched-asfr", type=Path, required=True)
    parser.add_argument("--abm-event-semantics", choices=["weighted-representative", "person-count"], required=True)
    parser.add_argument("--initial-state-policy", choices=["resampled-per-replicate", "fixed-country-origin"], required=True)
    parser.add_argument("--prototype-count", type=int, default=32)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/russia-abm-2036"))
    args = parser.parse_args()
    if args.prototype_count < 1:
        parser.error("--prototype-count must be positive")
    abm_description = abm_semantics_description(
        args.abm_event_semantics, args.initial_state_policy, args.prototype_count
    )

    legacy = read_forecast(args.legacy_wpp_forecast, "legacy_wpp", "empirical_tfr")
    native_wpp = read_forecast(args.native_wpp_forecast, "native_wpp", "wpp_asfr_fallback")
    hse = read_forecast(args.hse_forecast, "hse", "hse_rfd_asfr_all_births")
    hse_matched = read_forecast(
        args.hse_matched_forecast, "hse_matched", "hse_rfd_asfr_all_births"
    )
    comparison = legacy.join(native_wpp, how="inner").join(hse, how="inner").join(
        hse_matched, how="inner"
    ).reset_index()

    comparison["hse_native_minus_wpp_native"] = (
        comparison["hse_median"] - comparison["native_wpp_median"]
    )
    comparison["hse_matched_minus_wpp_native"] = (
        comparison["hse_matched_median"] - comparison["native_wpp_median"]
    )
    comparison["legacy_minus_wpp_native"] = (
        comparison["legacy_wpp_median"] - comparison["native_wpp_median"]
    )
    comparison["hse_native_delta_percent"] = (
        100.0 * comparison["hse_native_minus_wpp_native"] / comparison["native_wpp_median"]
    )
    comparison["hse_native_80_interval_width"] = comparison["hse_q90"] - comparison["hse_q10"]
    comparison["native_wpp_80_interval_width"] = (
        comparison["native_wpp_q90"] - comparison["native_wpp_q10"]
    )
    comparison["hse_matched_80_interval_width"] = (
        comparison["hse_matched_q90"] - comparison["hse_matched_q10"]
    )

    panel = pd.read_csv(args.wpp_panel, low_memory=False)
    rus_origin = panel.loc[
        (panel["iso3"] == "RUS") & (panel["year"] == 2023) & panel["age"].between(15, 49),
        "asfr_per_woman_year",
    ]
    if len(rus_origin) != 35 or rus_origin.isna().any():
        raise ValueError("WPP single-age ASFR for Russia in 2023 must contain 35 valid ages")
    wpp_raw_tfr = float(rus_origin.sum())

    observed = pd.read_csv(args.observed_tfr)
    observed_rus = observed.loc[
        (observed["iso3"] == "RUS") & (observed["year"] == 2023), "tfr"
    ].dropna()
    if observed_rus.empty:
        raise ValueError("UN empirical portal TFR for Russia in 2023 is unavailable")
    empirical_tfr = float(observed_rus.median())
    observed_sources = observed.loc[
        (observed["iso3"] == "RUS") & (observed["year"] == 2023), "sources"
    ]
    source_metadata = "; ".join(sorted(set(observed_sources.dropna().astype(str))))

    def asfr_sum(path: Path) -> float:
        table = pd.read_csv(path)
        row = table.loc[table["year"] == 2023]
        if len(row) != 1:
            raise ValueError(f"{path} must contain exactly one 2023 ASFR row")
        return float(row[[f"age_{age}" for age in AGES]].iloc[0].sum())

    hse_tfr = asfr_sum(args.hse_asfr)
    matched_hse_tfr = asfr_sum(args.hse_matched_asfr)
    hse_scale_factor = matched_hse_tfr / hse_tfr
    if abs(matched_hse_tfr - wpp_raw_tfr) > 1e-6:
        raise ValueError(
            "Level-matched HSE 2023 ASFR does not match the native WPP 2023 TFR "
            f"({matched_hse_tfr:.8f} vs {wpp_raw_tfr:.8f})"
        )

    final = comparison.loc[comparison["year"] == 2036].iloc[0]
    native_gap = comparison["hse_native_minus_wpp_native"]
    matched_gap = comparison["hse_matched_minus_wpp_native"]
    legacy_gap = comparison["legacy_minus_wpp_native"]
    mean_80_widths = {
        "Legacy WPP + empirical": float((comparison["legacy_wpp_q90"] - comparison["legacy_wpp_q10"]).mean()),
        "Native WPP": float(comparison["native_wpp_80_interval_width"].mean()),
        "Native HSE": float(comparison["hse_native_80_interval_width"].mean()),
        "HSE level-matched": float(comparison["hse_matched_80_interval_width"].mean()),
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(
        args.out_dir / "russia_abm_four_variant_comparison_2024_2036.csv", index=False
    )

    report = f"""# Russia: ABM fertility-source comparison, 2024–2036

## Experimental design

All four runs use the same ABM implementation and behavioural priors, forecast origin 2023, WPP2024 female population stocks at the origin and WPP2024 Medium female mortality. Simulated person-years are approximated from the starting stock and age-specific `qx` as `stock × (1 − qx/2)`; this assumes deaths are uniformly distributed within each annual step and omits migration. Seed: 20261229; 200 event-process replicates; forecast horizon 2024–2036.

{abm_description}

| Variant | Fertility input | Purpose |
|---|---|---|
| Legacy WPP + empirical | WPP age profile scaled to the pinned NeuralTFR/UN empirical TFR series | Preserve the previous project baseline for audit |
| Native WPP | WPP2024 ASFR without external TFR rescaling | Native WPP source baseline |
| Native HSE | HSE RFD all-birth ASFR without rescaling | Native HSE source scenario |
| HSE level-matched | HSE RFD age schedule multiplied by one constant so its 2023 TFR equals native WPP 2023 TFR | Compare age profile/trend conditional on a common 2023 TFR level |

## 2023 input reconciliation

| Input | TFR / ASFR sum |
|---|---:|
| Native WPP2024 ASFR, ages 15–49 | {wpp_raw_tfr:.6f} |
| Legacy UN empirical portal value used by the prior WPP baseline | {empirical_tfr:.6f} |
| Native HSE RFD all-birth ASFR, ages 15–49 | {hse_tfr:.6f} |
| HSE RFD after level matching to native WPP | {matched_hse_tfr:.6f} |

The legacy baseline's 2023 UN empirical portal record is tagged {source_metadata or "not recorded"} in the pinned input. It is not labelled as a registered-birth (Register) observation. The report keeps this older calibration as an audit comparator, but does not treat it as the native WPP2024 level.

The HSE level-matching multiplier is {hse_scale_factor:.9f}. It is applied uniformly to every HSE age rate and historical year; it preserves the HSE relative age pattern and time trend but does not remove the provider's territorial-definition difference.

The youngest HSE field is the provider's 15-and-younger group, represented in the ABM age-15 slot; ages 16–49 are single-year groups. HSE RFD describes Russia in borders before 17 March 2014, whereas WPP2024 exposure and mortality use the WPP territorial definition. Even the level-matched comparison is therefore a source-sensitivity experiment, not a fully harmonized territorial forecast.

## Median TFR in 2036

| Variant | Median TFR |
|---|---:|
| Legacy WPP + empirical | {float(final['legacy_wpp_median']):.4f} |
| Native WPP2024 | {float(final['native_wpp_median']):.4f} |
| Native HSE RFD | {float(final['hse_median']):.4f} |
| HSE RFD, WPP-level matched | {float(final['hse_matched_median']):.4f} |

## Source effects

| Contrast | 2036 median difference | Mean absolute annual median difference, 2024–2036 | Maximum absolute annual median difference |
|---|---:|---:|---:|
| Native HSE minus native WPP | {float(final['hse_native_minus_wpp_native']):+.4f} | {float(native_gap.abs().mean()):.4f} | {float(native_gap.abs().max()):.4f} |
| Level-matched HSE minus native WPP | {float(final['hse_matched_minus_wpp_native']):+.4f} | {float(matched_gap.abs().mean()):.4f} | {float(matched_gap.abs().max()):.4f} |
| Legacy WPP+empirical minus native WPP | {float(final['legacy_minus_wpp_native']):+.4f} | {float(legacy_gap.abs().mean()):.4f} | {float(legacy_gap.abs().max()):.4f} |

The level-matched contrast is the more informative test of differences in age pattern and historical trend, conditional on a common 2023 TFR. The native-source contrast combines differences in both level and age-specific schedule. The legacy contrast quantifies how much the previous external empirical TFR calibration changes the WPP baseline.

Annual medians, means, 80% and 95% simulation intervals, and all pairwise differences are in russia_abm_four_variant_comparison_2024_2036.csv.

## Mean 80% interval width, 2024–2036

| Variant | Mean q90 − q10 |
|---|---:|
| Legacy WPP + empirical | {mean_80_widths["Legacy WPP + empirical"]:.6f} |
| Native WPP | {mean_80_widths["Native WPP"]:.6f} |
| Native HSE | {mean_80_widths["Native HSE"]:.6f} |
| HSE level-matched | {mean_80_widths["HSE level-matched"]:.6f} |

## Interpretation limits

These are controlled source-sensitivity scenarios, not a validation of future accuracy. {abm_description} The reported intervals are process-only and conditional on the fixed sampled latent-state population and fixed behavioural priors; they do not include uncertainty in initial-state composition, behavioural parameters, priors, data vintage, migration or model structure. The very narrow interval widths above must not be interpreted as total predictive uncertainty. The HSE territory and age-group definitions are not identical to WPP2024. The level-matched HSE series is a derived sensitivity input, not a separately published HSE series.
"""
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
