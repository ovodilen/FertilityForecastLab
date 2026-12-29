#!/usr/bin/env python3
"""Compare Russian ABM forecasts with WPP and HSE RFD fertility schedules."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

AGES = range(15, 50)
YEARS = list(range(2024, 2037))


def read_forecast(path: Path, label: str, expected_source: str) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"iso3", "origin", "year", "replicates", "tfr_calibration_source",
                "median", "mean", "q025", "q10", "q90", "q975"}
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wpp-forecast", type=Path, required=True)
    parser.add_argument("--hse-forecast", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--observed-tfr", type=Path, required=True)
    parser.add_argument("--hse-asfr", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/russia-abm-2036"))
    args = parser.parse_args()

    wpp = read_forecast(args.wpp_forecast, "wpp", "empirical_tfr")
    hse = read_forecast(args.hse_forecast, "hse", "hse_rfd_asfr_all_births")
    comparison = wpp.join(hse, how="inner").reset_index()
    comparison["median_delta_hse_minus_wpp"] = comparison["hse_median"] - comparison["wpp_median"]
    comparison["median_delta_percent"] = (
        100.0 * comparison["median_delta_hse_minus_wpp"] / comparison["wpp_median"]
    )
    comparison["wpp_80_interval_width"] = comparison["wpp_q90"] - comparison["wpp_q10"]
    comparison["hse_80_interval_width"] = comparison["hse_q90"] - comparison["hse_q10"]

    panel = pd.read_csv(args.wpp_panel, low_memory=False)
    rus_origin = panel.loc[
        (panel["iso3"] == "RUS") & (panel["year"] == 2023) & panel["age"].between(15, 49),
        "asfr_per_woman_year",
    ]
    if rus_origin.empty or rus_origin.isna().all():
        raise ValueError("WPP single-age ASFR for Russia in 2023 is unavailable")
    wpp_raw_tfr = float(rus_origin.sum())

    observed = pd.read_csv(args.observed_tfr)
    observed_rus = observed.loc[
        (observed["iso3"] == "RUS") & (observed["year"] == 2023), "tfr"
    ].dropna()
    if observed_rus.empty:
        raise ValueError("Observed empirical TFR for Russia in 2023 is unavailable")
    empirical_tfr = float(observed_rus.median())

    hse_data = pd.read_csv(args.hse_asfr)
    hse_row = hse_data.loc[hse_data["year"] == 2023]
    if len(hse_row) != 1:
        raise ValueError("HSE RFD must contain exactly one 2023 ASFR row")
    hse_tfr = float(hse_row[[f"age_{age}" for age in AGES]].iloc[0].sum())

    final = comparison.loc[comparison["year"] == 2036].iloc[0]
    mean_abs_delta = float(comparison["median_delta_hse_minus_wpp"].abs().mean())
    max_abs_delta = float(comparison["median_delta_hse_minus_wpp"].abs().max())
    delta_2036 = float(final["median_delta_hse_minus_wpp"])

    args.out_dir.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(args.out_dir / "russia_abm_wpp_vs_hse_2024_2036.csv", index=False)

    report = f"""# Russia: ABM comparison, 2024–2036

## Design

- Common forecast origin: **2023**; forecast years: **2024–2036**.
- Two runs of the same ABM code, priors, configuration, seed and WPP demographic inputs.
- **200 stochastic replicates** per run; **32 representative agents per single age**.
- WPP baseline: WPP single-age ASFR age profile, scaled to the observed empirical Russia TFR through 2023.
- HSE run: HSE RFD all-birth ASFR schedule through 2023, without rescaling to the external empirical TFR.
- Both runs use identical WPP female population exposure at the 2023 origin and WPP2024 Medium female mortality, including its future schedule. Only the fertility schedule changes.

## 2023 fertility input check

| Input | TFR / ASFR sum |
|---|---:|
| WPP raw ASFR sum, ages 15–49 | {wpp_raw_tfr:.6f} |
| Empirical TFR used to scale the WPP baseline | {empirical_tfr:.6f} |
| HSE RFD all-birth ASFR sum, ages 15–49 | {hse_tfr:.6f} |

The youngest HSE field is the provider's **15-and-younger** group, represented in the ABM age-15 slot; ages 16–49 are single-year groups. HSE RFD describes Russia in borders before 17 March 2014, whereas WPP exposure and mortality use the WPP territorial definition. This is a hybrid-source sensitivity comparison, not a fully harmonized territorial forecast.

## Forecast comparison

| Metric | Result |
|---|---:|
| WPP-based ABM median TFR in 2036 | {float(final['wpp_median']):.4f} |
| HSE-based ABM median TFR in 2036 | {float(final['hse_median']):.4f} |
| HSE minus WPP median in 2036 | {delta_2036:+.4f} |
| Mean absolute annual median difference, 2024–2036 | {mean_abs_delta:.4f} |
| Maximum absolute annual median difference, 2024–2036 | {max_abs_delta:.4f} |

Annual medians, means, 80% and 95% simulation intervals, and the HSE-minus-WPP differences are in russia_abm_wpp_vs_hse_2024_2036.csv.

## Interpretation limits

This isolates the effect of replacing the Russian fertility schedule while holding the ABM, priors, population exposure, mortality and run settings fixed. The intervals represent stochastic simulation variation conditional on fixed behavioural priors; they are not full predictive intervals and do not include parameter, data-vintage, migration or structural uncertainty. The results are scenario sensitivities, not a claim that one source is universally more accurate.
"""
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
