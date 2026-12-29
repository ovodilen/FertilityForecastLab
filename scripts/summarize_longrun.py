#!/usr/bin/env python3
"""Summarize a 2023–2100 three-method scenario without horizon leakage."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

MILESTONES = [2038, 2050, 2075, 2100]
QUANTILES = ["q025", "q10", "median", "q90", "q975"]


def markdown_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No rows."
    columns = list(frame.columns)
    values = [[str(value) if not isinstance(value, float) else f"{value:.3f}" for value in row]
              for row in frame.itertuples(index=False, name=None)]
    widths = [max(len(str(column)), *(len(row[i]) for row in values)) for i, column in enumerate(columns)]
    header = "| " + " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(columns)) + " |"
    divider = "| " + " | ".join("-" * width for width in widths) + " |"
    rows = ["| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(row)) + " |"
            for row in values]
    return "\n".join([header, divider, *rows])


def build_milestones(forecasts: pd.DataFrame) -> pd.DataFrame:
    required = {"model", "iso3", "origin", "year", *QUANTILES}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"forecast input lacks {sorted(missing)}")
    if forecasts.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("duplicate model/country/origin/year rows")
    frames = []
    for year in MILESTONES:
        subset = forecasts[(forecasts["origin"] == 2023) & (forecasts["year"] == year)].copy()
        if subset.empty:
            continue
        subset["milestone"] = year
        frames.append(subset[["model", "iso3", "milestone", *QUANTILES]])
    if not frames:
        raise ValueError("no requested milestone years are present")
    return pd.concat(frames, ignore_index=True).sort_values(["iso3", "milestone", "model"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--bayes-dir", type=Path, required=True)
    parser.add_argument("--abm-forecast", type=Path, required=True,
                        help="raw ABM output with per-territory TFR calibration source")
    parser.add_argument("--abm-replicates", type=int, required=True)
    parser.add_argument("--agents-per-age", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/longrun"))
    args = parser.parse_args()

    forecasts = pd.read_csv(args.forecasts)
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3", "year", "age"])
    abm_raw = pd.read_csv(args.abm_forecast)
    milestones = build_milestones(forecasts)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    milestones.to_csv(args.out_dir / "milestone_quantiles.csv", index=False)

    availability = (forecasts.groupby("model").agg(
        first_year=("year", "min"), last_year=("year", "max"),
        forecast_rows=("year", "size"), countries=("iso3", "nunique"),
    ).reset_index())
    availability.to_csv(args.out_dir / "forecast_availability.csv", index=False)

    bayes_versions = sorted(args.bayes_dir.glob("bayesTFR_version_*.txt"))
    bayes_diagnostics = sorted(args.bayes_dir.glob("diagnostics_*.txt"))
    latest_observed = observed.dropna(subset=["tfr"]).groupby("iso3")["year"].max()
    latest_wpp = int(wpp["year"].max())
    abm_countries = sorted(abm_raw.iso3.unique())
    wpp_countries = sorted(wpp.iso3.dropna().unique())
    if set(abm_countries) != set(wpp_countries):
        missing = sorted(set(wpp_countries) - set(abm_countries))
        extra = sorted(set(abm_countries) - set(wpp_countries))
        raise ValueError(f"ABM must cover every WPP area; missing={missing}, extra={extra}")
    if "tfr_calibration_source" not in abm_raw.columns:
        raise ValueError("raw ABM forecast lacks tfr_calibration_source")
    sources_by_area = abm_raw.groupby("iso3")["tfr_calibration_source"].agg(lambda values: set(values))
    allowed_sources = {"empirical_tfr", "wpp_asfr_fallback", "hse_rfd_asfr_all_births"}
    unknown_sources = sorted(
        set(abm_raw.tfr_calibration_source.dropna().unique()) - allowed_sources
    )
    if unknown_sources:
        raise ValueError(f"unknown ABM TFR calibration sources: {unknown_sources}")
    if not sources_by_area.map(lambda values: len(values) == 1).all():
        raise ValueError("a territory has inconsistent ABM TFR calibration sources")
    fallback_areas = sorted(
        area for area, sources in sources_by_area.items() if "wpp_asfr_fallback" in sources
    )
    empirical_areas = sorted(
        area for area, sources in sources_by_area.items() if "empirical_tfr" in sources
    )
    hse_rfd_areas = sorted(
        area for area, sources in sources_by_area.items()
        if "hse_rfd_asfr_all_births" in sources
    )
    bayes_countries = sorted(forecasts.loc[forecasts.model == "BayesTFR", "iso3"].unique())
    neural_countries = sorted(forecasts.loc[forecasts.model == "NeuralTFR", "iso3"].unique())

    lines = [
        "# Long-run fertility scenario: 2023–2100",
        "",
        "This is a **scenario comparison**, not a 2100-validated forecast ranking. All models start from the 2023 origin. BayesTFR and the ABM are projected to 2100; the published NeuralTFR is included only through its direct 15-year horizon, ending in 2038. No NeuralTFR extrapolation is silently added after 2038.",
        "",
        "## Model coverage",
        "",
        markdown_table(availability),
        "",
        "## Scenario assumptions",
        "",
        f"- ABM covers all {len(abm_countries)} WPP territories; {args.abm_replicates} independent stochastic replicates; {args.agents_per_age} weighted representatives per single age.",
        f"- Empirical-TFR calibration: {len(empirical_areas)} territories; HSE RFD all-birth ASFR override: {len(hse_rfd_areas)} ({', '.join(hse_rfd_areas) or 'none'}); WPP-ASFR fallback: {len(fallback_areas)} ({', '.join(fallback_areas) or 'none'}).",
        "- Russian ABM fertility uses HSE RFD all-birth ASFR when supplied; WPP2024 female exposure and mortality qx remain the population and mortality inputs. HSE RFD territory is Russia within borders as of 17 March 2014; this hybrid source definition is not fully boundary-harmonized with WPP2024.",
        "- For other areas without observed empirical TFR, the original WPP age-specific ASFR schedule is retained; these trajectories are not empirically calibrated.",
        "- ABM mortality uses WPP2024 Medium female age-specific qx projections from 2024 onward.",
        "- ABM v0.2 samples births and survival at representative-agent level. Its intervals quantify stochastic simulation variation conditional on fixed priors; they do not yet include parameter, data-vintage, migration or structural uncertainty.",
        f"- BayesTFR countries: {len(bayes_countries)}; forecast summaries are produced by the official R package. Diagnostics found: {len(bayes_diagnostics)}; saved package version records: {len(bayes_versions)}.",
        f"- NeuralTFR countries: {len(neural_countries)} in the imported direct-forecast file; direct forecast ends at 2038.",
        f"- Latest empirical TFR year across the source panel: {int(latest_observed.max())}; WPP scenario data extend to {latest_wpp}.",
        "",
        "## Milestone quantiles",
        "",
        markdown_table(milestones),
        "",
        "## Interpretation",
        "",
        "- Compare the three methods directly only through 2038 and only on the intersection of countries with forecasts from every method.",
        "- From 2039 to 2100, the direct NeuralTFR result is out of horizon. The remaining ABM/BayesTFR paths are alternative scenario projections, not a three-way validated forecast contest.",
        "- BayesTFR posterior intervals include hierarchical-model uncertainty under its statistical assumptions. ABM intervals condition on fixed behavioural priors and model structure.",
        "- The ABM excludes international migration, male/partner agents, kinship networks and endogenous socio-economic transitions. These omissions can materially affect long-run fertility.",
        "- WPP2024 is a current revised historical data vintage. Using values only through 2023 prevents simple future-year leakage but does not recreate exact data vintages available in 2023.",
        "- This analysis does not yet claim that the reconstructed ABM is equal to or better than NeuralTFR or BayesTFR.",
        "",
        "## BayesTFR diagnostics",
        "",
    ]
    if bayes_versions:
        lines.extend([f"- {path.name}: {path.read_text(encoding='utf-8').strip()}" for path in bayes_versions])
    else:
        lines.append("- No BayesTFR version record found.")
    if bayes_diagnostics:
        for path in bayes_diagnostics:
            lines.extend(["", f"### {path.name}", ""])
            lines.extend("> " + line for line in path.read_text(encoding="utf-8").splitlines()[:100])
    else:
        lines.append("- No BayesTFR diagnostics files found.")
    lines.extend([
        "",
        "## Provenance",
        "",
        "- UN World Population Prospects 2024: https://population.un.org/wpp/",
        "- NeuralTFR upstream runs: https://github.com/FaMori/NeuralTFR",
        "- BayesTFR R package: https://cran.r-project.org/package=bayesTFR",
        "- Agent-based model paper: https://doi.org/10.31857/S0869587323010048",
        "",
    ])
    report = "\n".join(lines)
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(f"Long-run report written to {args.out_dir / 'README.md'}")
    print(f"Milestone rows: {len(milestones)}; models: {sorted(milestones.model.unique())}")


if __name__ == "__main__":
    main()
