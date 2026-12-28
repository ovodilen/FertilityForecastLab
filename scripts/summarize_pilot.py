#!/usr/bin/env python3
"""Write a compact, provenance-aware report for the first five-country pilot."""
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
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--paired", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    scores = pd.read_csv(args.scores)
    paired = pd.read_csv(args.paired)
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3", "year", "age"])
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    forecasts = pd.read_csv(args.forecasts, usecols=["model", "iso3", "origin", "year"])

    origins = sorted(forecasts.origin.unique().tolist())
    countries = sorted(forecasts.iso3.dropna().unique().tolist())
    models = sorted(forecasts.model.unique().tolist())
    lines = [
        "# FertilityForecastLab: historical pilot",
        "",
        "This is a **five-country diagnostic pilot**, not a global model ranking. NeuralTFR and BayesTFR are the recorded upstream forecasts at the same historical origins; the ABM is the current independent reconstruction, run with 10 stochastic replicates and 32 weighted agents per age.",
        "",
        "## Input coverage",
        "",
        f"- WPP single-age panel: {len(wpp):,} rows, {wpp.iso3.nunique():,} mapped ISO3 areas, years {wpp.year.min()}–{wpp.year.max()}, ages {wpp.age.min()}–{wpp.age.max()}.",
        f"- Empirical TFR panel: {len(observed):,} observed country-years for {observed.iso3.nunique():,} ISO3 areas, years {observed.year.min()}–{observed.year.max()}.",
        f"- Pilot forecast countries: {', '.join(countries)}.",
        f"- Forecast origins: {', '.join(map(str, origins))}; direct horizon: 15 years.",
        f"- Methods present: {', '.join(models)}.",
        "- Only country-origin-year cells with forecasts from every included method and a reported observed TFR are used in paired comparisons.",
        "",
        "## Point and probabilistic scores",
        "",
        markdown_table(scores),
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
