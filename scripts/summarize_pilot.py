#!/usr/bin/env python3
"""Write a provenance-aware five-country pilot report with pooled common-cohort scores."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from fertility_lab.metrics import interval_coverage, interval_score, mae, pinball_loss, rmse, smape


def markdown_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No rows."
    columns = list(frame.columns)
    values = [[str(value) if not isinstance(value, (float, np.floating)) else f"{value:.4f}"
               for value in row] for row in frame.itertuples(index=False, name=None)]
    widths = [max(len(str(column)), *(len(row[index]) for row in values))
              for index, column in enumerate(columns)]
    header = "| " + " | ".join(str(column).ljust(widths[index])
                              for index, column in enumerate(columns)) + " |"
    separator = "| " + " | ".join("-" * width for width in widths) + " |"
    rows = ["| " + " | ".join(value.ljust(widths[index])
                              for index, value in enumerate(row)) + " |" for row in values]
    return "\n".join([header, separator, *rows])


def score_group(group: pd.DataFrame) -> dict:
    y = group["tfr"].to_numpy(dtype=float)
    p = group["median"].to_numpy(dtype=float)
    q10 = group["q10"].to_numpy(dtype=float)
    q90 = group["q90"].to_numpy(dtype=float)
    q025 = group["q025"].to_numpy(dtype=float)
    q975 = group["q975"].to_numpy(dtype=float)
    return {
        "n_country_years": len(group),
        "n_countries": group["iso3"].nunique(),
        "MAE": mae(y, p),
        "RMSE": rmse(y, p),
        "sMAPE_pct": smape(y, p),
        "coverage_80": interval_coverage(y, q10, q90),
        "coverage_95": interval_coverage(y, q025, q975),
        "interval_score_80": interval_score(y, q10, q90, 0.20),
        "interval_score_95": interval_score(y, q025, q975, 0.05),
        "pinball_10": pinball_loss(y, q10, 0.10),
        "pinball_50": pinball_loss(y, p, 0.50),
        "pinball_90": pinball_loss(y, q90, 0.90),
    }


def country_score_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Score each model by country on the exact common evaluation cohort."""
    rows = []
    for (model, iso3), group in frame.groupby(["model", "iso3"], sort=True):
        actual = group["tfr"].to_numpy(dtype=float)
        predicted = group["median"].to_numpy(dtype=float)
        rows.append({
            "model": model,
            "iso3": iso3,
            "n_country_years": len(group),
            "MAE": mae(actual, predicted),
            "RMSE": rmse(actual, predicted),
            "bias": float(np.mean(predicted - actual)),
        })
    return pd.DataFrame(rows).sort_values(["model", "iso3"]).reset_index(drop=True)


def abm_semantics_description(
    event_semantics: str,
    initial_state_policy: str,
) -> tuple[str, str]:
    """Describe exactly which ABM implementation and uncertainty are being reported."""
    if event_semantics == "person-count":
        event_text = (
            "ABM birth and survival events are sampled over real person counts in "
            "compressed latent-state groups."
        )
    else:
        event_text = (
            "This run uses the archived weighted-representative event mechanism, "
            "where representative events are expanded by person weights."
        )

    if initial_state_policy == "fixed-country-origin":
        state_text = (
            "The initial latent-state population is sampled once per country/origin "
            "and held fixed across event replicates; intervals condition on that "
            "sampled state and do not include uncertainty in its latent composition."
        )
    else:
        state_text = (
            "The latent-state population is re-sampled within each event replicate; "
            "intervals mix event-process variation with initialization variation."
        )
    return event_text, state_text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True,
                        help="scores calculated by evaluate.py on the common cohort")
    parser.add_argument("--available-scores", type=Path, default=None,
                        help="descriptive scores over each model's full coverage")
    parser.add_argument("--paired", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--abm-replicates", type=int, default=10)
    parser.add_argument("--agents-per-age", type=int, default=32)
    parser.add_argument("--abm-event-semantics", choices=["weighted-representative", "person-count"], default="weighted-representative")
    parser.add_argument("--initial-state-policy", choices=["resampled-per-replicate", "fixed-country-origin"], default="resampled-per-replicate")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    scores_by_origin = pd.read_csv(args.scores)
    available_scores = (pd.read_csv(args.available_scores)
                        if args.available_scores and args.available_scores.is_file()
                        else pd.DataFrame())
    paired = pd.read_csv(args.paired)
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3", "year", "age"])
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    forecasts = pd.read_csv(args.forecasts)

    observed_annual = (observed.dropna(subset=["tfr"])
                       .groupby(["iso3", "year"], as_index=False)["tfr"].median())
    scored = forecasts.merge(observed_annual, on=["iso3", "year"], how="inner",
                             validate="many_to_one")
    required = {"model", "iso3", "origin", "year", "median", "q025", "q10", "q90", "q975"}
    missing = required - set(scored.columns)
    if missing:
        raise ValueError(f"Forecasts lack required columns: {sorted(missing)}")

    cell_keys = ["iso3", "origin", "year"]
    model_cells = {
        model: set(map(tuple, part[cell_keys].itertuples(index=False, name=None)))
        for model, part in scored.groupby("model")
    }
    common_cells = set.intersection(*model_cells.values()) if model_cells else set()
    if not common_cells:
        raise ValueError("No common observed country-origin-year cells across all models")
    common_index = pd.MultiIndex.from_tuples(sorted(common_cells), names=cell_keys)
    common = scored.set_index(cell_keys).loc[common_index].reset_index()

    pooled_rows = []
    for model, group in common.groupby("model"):
        pooled_rows.append({"model": model, **score_group(group)})
    pooled_scores = pd.DataFrame(pooled_rows).sort_values("MAE")
    origin_rows = []
    for (model, origin), group in common.groupby(["model", "origin"]):
        origin_rows.append({"model": model, "origin": int(origin), **score_group(group)})
    common_by_origin = pd.DataFrame(origin_rows).sort_values(["origin", "model"])
    availability = (forecasts.groupby("model").agg(
        forecast_rows=("year", "size"), countries=("iso3", "nunique")
    ).reset_index())

    out_dir = args.out.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    pooled_scores.to_csv(out_dir / "common-cohort-scores.csv", index=False)
    common_by_origin.to_csv(out_dir / "common-cohort-by-origin.csv", index=False)
    country_scores = country_score_table(common)
    country_scores.to_csv(out_dir / "country-scores.csv", index=False)

    origins = sorted(common.origin.unique().tolist())
    models = sorted(common.model.unique().tolist())
    abm_countries = sorted(common.loc[common.model == "ABM-reconstruction", "iso3"].unique())
    common_countries = sorted(common.iso3.unique())
    event_description, state_description = abm_semantics_description(
        args.abm_event_semantics, args.initial_state_policy
    )
    lines = [
        "# FertilityForecastLab: historical pilot",
        "",
        "This is a **five-country diagnostic pilot**, not a global model ranking. " + event_description + " " + state_description + " NeuralTFR and BayesTFR are imported as recorded upstream forecasts. Every direct model comparison below uses the identical observed country-origin-year intersection.",
        "",
        "## Input coverage",
        "",
        f"- WPP single-age panel: {len(wpp):,} rows, {wpp.iso3.nunique():,} mapped ISO3 areas, years {wpp.year.min()}–{wpp.year.max()}, ages {wpp.age.min()}–{wpp.age.max()}.",
        f"- Empirical TFR panel: {len(observed_annual):,} observed country-years for {observed_annual.iso3.nunique():,} ISO3 areas, years {observed_annual.year.min()}–{observed_annual.year.max()}.",
        f"- ABM pilot countries: {', '.join(abm_countries)}.",
        f"- Common comparison cohort: {len(common_countries)} countries ({', '.join(common_countries)}), {len(common_cells)} country-origin-year cells.",
        f"- Forecast origins: {', '.join(map(str, origins))}; direct horizon: 15 years.",
        f"- Methods present: {', '.join(models)}.",
        f"- ABM configuration: {args.abm_replicates} event replicates, {args.agents_per_age} latent-state prototypes per single age; event semantics: {args.abm_event_semantics}; initial-state policy: {args.initial_state_policy}.",
        "",
        "### Forecast availability by model",
        "",
        markdown_table(availability),
        "",
        "### Pooled point and probabilistic scores on the common cohort",
        "",
        markdown_table(pooled_scores),
        "",
        "### Scores by forecast origin on the common cohort",
        "",
        markdown_table(common_by_origin),
        "",
        "### Country-level scores on the common cohort",
        "",
        markdown_table(country_scores),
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
        "- " + state_description + " Neither policy currently includes uncertainty in behavioural parameters, data vintage, migration or model structure.",
        "- Historical ABM mortality is held at the forecast-origin WPP schedule. Future mortality scenarios are excluded from backtests.",
        "- NeuralTFR and BayesTFR are not re-trained in this job. Their recorded forecasts are imported from the pinned upstream repository; BayesTFR's MCMC output is the upstream historical re-estimation.",
        "- No conclusion that ABM is equal to or better than NeuralTFR follows from a small pilot. The next step is full-country replication and behavioural calibration.",
        "",
    ]
    report_path = out_dir / "README.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Pilot report written to {report_path}")
    print(markdown_table(pooled_scores))


if __name__ == "__main__":
    main()
