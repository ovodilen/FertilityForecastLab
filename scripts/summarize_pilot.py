#!/usr/bin/env python3
"""Write a compact, provenance-aware report for the five-country diagnostic pilot."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def markdown_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No rows."
    columns = list(frame.columns)
    values = [[str(value) if not isinstance(value, float) else f"{value:.4f}" for value in row]
              for row in frame.itertuples(index=False, name=None)]
    widths = [max(len(str(column)), *(len(row[index]) for row in values))
              for index, column in enumerate(columns)]
    header = "| " + " | ".join(str(column).ljust(widths[index])
                              for index, column in enumerate(columns)) + " |"
    separator = "| " + " | ".join("-" * width for width in widths) + " |"
    rows = ["| " + " | ".join(value.ljust(widths[index])
                              for index, value in enumerate(row)) + " |" for row in values]
    return "\n".join([header, separator, *rows])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True,
                        help="scores calculated on the identical model/country/year cohort")
    parser.add_argument("--available-scores", type=Path, default=None,
                        help="optional descriptive scores over each model's full available coverage")
    parser.add_argument("--paired", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    scores = pd.read_csv(args.scores)
    available_scores = (pd.read_csv(args.available_scores)
                        if args.available_scores and args.available_scores.is_file()
                        else pd.DataFrame())
    paired = pd.read_csv(args.paired)
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3", "year", "age"])
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    forecasts = pd.read_csv(args.forecasts, usecols=["model", "iso3", "origin", "year"])

    origins = sorted(forecasts.origin.unique().tolist())
    models = sorted(forecasts.model.unique().tolist())
    abm_countries = sorted(
        forecasts.loc[forecasts.model == "ABM-reconstruction", "iso3"].dropna().unique()
    )
    model_cells = {
        model: set(map(tuple, part[["iso3", "origin", "year"]].itertuples(index=False, name=None)))
        for model, part in forecasts.groupby("model")
    }
    common_cells = set.intersection(*model_cells.values()) if model_cells else set()
    common_countries = sorted({cell[0] for cell in common_cells})
    availability = (forecasts.groupby("model").agg(
        forecast_rows=("year", "size"), countries=("iso3", "nunique")
    ).reset_index())

    lines = [
        "# FertilityForecastLab: historical pilot",
        "",
        "This is a **five-country diagnostic pilot**, not a global model ranking. The ABM is run for the five pilot countries; NeuralTFR and BayesTFR are imported as recorded upstream forecasts. The main score table and paired tests use the exact intersection of country-origin-year observations available for all three models.",
        "",
        "## Input coverage",
        "",
        f"- WPP single-age panel: {len(wpp):,} rows, {wpp.iso3.nunique():,} mapped ISO3 areas, years {wpp.year.min()}–{wpp.year.max()}, ages {wpp.age.min()}–{wpp.age.max()}.",
        f"- Empirical TFR panel: {len(observed):,} observed country-years for {observed.iso3.nunique():,} ISO3 areas, years {observed.year.min()}–{observed.year.max()}.",
        f"- ABM pilot countries: {', '.join(abm_countries)}.",
        f"- Common comparison cohort: {len(common_countries)} countries ({', '.join(common_countries)}), {len(common_cells)} country-origin-year cells.",
        f"- Forecast origins: {', '.join(map(str, origins))}; direct horizon: 15 years.",
        f"- Methods present: {', '.join(models)}.",
        "",
        "### Forecast availability by model",
        "",
        markdown_table(availability),
        "",
        "### Point and probabilistic scores on the common cohort",
        "",
        markdown_table(scores),
        "",
        "### Scores over each model's full coverage (descriptive only; not directly comparable)",
        "",
        markdown_table(available_scores),
        "",
        "## Country-paired comparison",
        "",
        markdown_table(paired) if not paired.empty else "No pairwise comparisons were estimable.",
        "",
        "## Interpretation limits",
        "",
        "- Five countries provide too few independent clusters for a strong inferential claim. Confidence intervals and adjusted p-values are exploratory.",
        "- The agent model uses latent-prior attributes for education, income, housing and reproductive behaviour. These are not yet estimated from harmonized individual survey microdata.",
        "- The ABM age-specific WPP fertility profile is scaled to the same empirical aggregate TFR panel used for the comparator models; this is a harmonization step, not a causal calibration of behavioural coefficients.",
        "- WPP2024 historical observations are a current revised data vintage. The origin cut excludes future-year observations but does not recreate the exact data revisions available to forecasters in 1995, 2000 or 2006; this is not yet a strict real-time vintage backtest.",
        "- The ABM intervals reflect stochastic simulation only. They do not yet include uncertainty in behavioural parameters, data vintage, migration or model structure; the very low empirical coverage in this pilot is evidence that interval calibration is unfinished.",
        "- Historical ABM mortality is held at the forecast-origin WPP schedule. Future mortality scenarios are excluded from backtests.",
        "- NeuralTFR and BayesTFR are not re-trained in this job. Their recorded forecasts are imported from the pinned upstream repository; BayesTFR's MCMC output is the upstream historical re-estimation.",
        "- No conclusion that ABM is equal to or better than NeuralTFR follows from a small pilot. The next step is full-country replication and behavioural calibration.",
        "",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Pilot report written to {args.out}")


if __name__ == "__main__":
    main()
