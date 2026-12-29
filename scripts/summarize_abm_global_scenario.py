#!/usr/bin/env python3
"""Summarize all-territory ABM 2023–2100 scenario coverage."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def build_report(abm: pd.DataFrame, neural: pd.DataFrame, wpp_codes: set[str]) -> tuple[str, pd.DataFrame]:
    required_abm = {"iso3", "year", "tfr_calibration_source"}
    required_neural = {"iso3", "year"}
    if missing := required_abm - set(abm.columns):
        raise ValueError(f"ABM input lacks {sorted(missing)}")
    if missing := required_neural - set(neural.columns):
        raise ValueError(f"NeuralTFR input lacks {sorted(missing)}")
    if abm.duplicated(["iso3", "year"]).any() or neural.duplicated(["iso3", "year"]).any():
        raise ValueError("duplicate territory-year forecast rows")

    abm_codes = set(abm.iso3.dropna().astype(str))
    if abm_codes != wpp_codes:
        raise ValueError(
            f"ABM must cover every WPP area; missing={sorted(wpp_codes - abm_codes)}, "
            f"extra={sorted(abm_codes - wpp_codes)}"
        )
    sources = abm.groupby("iso3")["tfr_calibration_source"].agg(lambda values: set(values))
    if not sources.map(lambda values: len(values) == 1).all():
        raise ValueError("a territory has inconsistent TFR calibration sources")
    allowed = {"empirical_tfr", "wpp_asfr_fallback", "hse_rfd_asfr_all_births"}
    if not sources.map(lambda values: values.issubset(allowed)).all():
        raise ValueError("unknown ABM TFR calibration source")

    fallback = sorted(area for area, values in sources.items() if "wpp_asfr_fallback" in values)
    calibrated = sorted(area for area, values in sources.items() if "empirical_tfr" in values)
    hse_rfd_areas = sorted(
        area for area, values in sources.items() if "hse_rfd_asfr_all_births" in values
    )
    neural_codes = set(neural.iso3.dropna().astype(str))
    common_codes = sorted(abm_codes & neural_codes)
    neural_first_year = int(neural.year.min()) if not neural.empty else None
    neural_last_year = int(neural.year.max()) if not neural.empty else None
    coverage = pd.DataFrame([
        {"model": "ABM-reconstruction", "territories": len(abm_codes),
         "forecast_rows": len(abm), "first_year": int(abm.year.min()), "last_year": int(abm.year.max())},
        {"model": "NeuralTFR", "territories": len(neural_codes),
         "forecast_rows": len(neural), "first_year": neural_first_year, "last_year": neural_last_year},
    ])
    report = "\n".join([
        "# All-territory ABM scenario: 2023–2100",
        "",
        f"- WPP2024 mapped territories: {len(wpp_codes)}.",
        f"- ABM forecasts: {len(abm_codes)} territories, {len(abm):,} rows, {int(abm.year.min())}–{int(abm.year.max())}.",
        f"- Empirical-TFR calibrated ABM territories: {len(calibrated)}.",
        f"- HSE RFD all-birth ASFR override: {len(hse_rfd_areas)} ({', '.join(hse_rfd_areas) or 'none'}).",
        "- HSE RFD is used only for Russian fertility when explicitly enabled; WPP2024 female exposure and mortality qx remain unchanged. HSE RFD describes Russia in borders as of 17 March 2014.",
        f"- WPP-ASFR fallback territories without observed empirical TFR: {len(fallback)} ({', '.join(fallback) or 'none'}).",
        f"- NeuralTFR direct forecast: {len(neural_codes)} territories, {len(neural):,} rows, "
        f"{neural_first_year if neural_first_year is not None else 'unavailable'}–"
        f"{neural_last_year if neural_last_year is not None else 'unavailable'}.",
        f"- ABM/NeuralTFR common territory cohort: {len(common_codes)}.",
        "",
        "## Interpretation",
        "",
        "- The ABM is run for every ISO3 area in the WPP2024 panel; the workflow fails rather than silently dropping a territory.",
        "- For territories without observed empirical TFR, WPP age-specific ASFR is used unchanged. Those fallback paths are not empirically calibrated.",
        "- NeuralTFR coverage is read from the actual pinned direct-forecast file; the common cohort is its intersection with ABM, not an assumed 237 areas.",
        "- NeuralTFR is included only through its direct forecast horizon; no values are extrapolated after its last recorded year.",
        "- This is scenario coverage, not validation of 2100 accuracy. ABM intervals condition on fixed behavioural priors and model structure.",
        "",
    ])
    return report, coverage


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abm", type=Path, required=True)
    parser.add_argument("--neural", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/abm-global-scenario"))
    args = parser.parse_args()
    abm = pd.read_csv(args.abm)
    neural = pd.read_csv(args.neural)
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3"])
    wpp_codes = set(wpp.iso3.dropna().astype(str).unique())
    report, coverage = build_report(abm, neural, wpp_codes)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    coverage.to_csv(args.out_dir / "forecast_coverage.csv", index=False)
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
