#!/usr/bin/env python3
"""Summarize four long-run fertility methods without redistributing IHME rows."""
from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

MILESTONES = [2038, 2050, 2075, 2100]
QUANTILES = ["q025", "q10", "median", "q90", "q975"]
ORIGINS = {
    "ABM-reconstruction": 2023,
    "BayesTFR": 2023,
    "NeuralTFR": 2023,
    "PooledSplineQR": 2023,
    "IHME GBD 2021": 2021,
}
MODELS_AT_MILESTONE = {
    2038: {"ABM-reconstruction", "BayesTFR", "NeuralTFR", "PooledSplineQR", "IHME GBD 2021"},
    2050: {"ABM-reconstruction", "BayesTFR", "IHME GBD 2021"},
    2075: {"ABM-reconstruction", "BayesTFR", "IHME GBD 2021"},
    2100: {"ABM-reconstruction", "BayesTFR", "IHME GBD 2021"},
}


def markdown_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No rows."
    columns = list(frame.columns)
    values = [
        [f"{value:.3f}" if isinstance(value, (float, np.floating)) else str(value)
         for value in row]
        for row in frame.itertuples(index=False, name=None)
    ]
    widths = [
        max(len(str(column)), *(len(row[i]) for row in values))
        for i, column in enumerate(columns)
    ]
    header = "| " + " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(columns)) + " |"
    divider = "| " + " | ".join("-" * width for width in widths) + " |"
    rows = [
        "| " + " | ".join(value.ljust(widths[i]) for i, value in enumerate(row)) + " |"
        for row in values
    ]
    return "\n".join([header, divider, *rows])


def validate_forecasts(forecasts: pd.DataFrame) -> None:
    required = {"model", "iso3", "origin", "year", *QUANTILES}
    missing = required - set(forecasts.columns)
    if missing:
        raise ValueError(f"forecast input lacks {sorted(missing)}")
    if forecasts.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("duplicate model/country/origin/year rows")
    unknown = sorted(set(forecasts["model"].dropna()) - set(ORIGINS))
    if unknown:
        raise ValueError(f"unknown forecast models: {unknown}")
    for model, origin in ORIGINS.items():
        subset = forecasts.loc[forecasts["model"] == model]
        if subset.empty:
            raise ValueError(f"no forecasts supplied for {model}")
        if set(subset["origin"].astype(int)) != {origin}:
            raise ValueError(f"{model} must use forecast origin {origin}")
        if (subset["year"] <= origin).any():
            raise ValueError(f"{model} contains years at or before its forecast origin")
        central = pd.to_numeric(subset["median"], errors="coerce")
        lower = pd.to_numeric(subset["q025"], errors="coerce")
        upper = pd.to_numeric(subset["q975"], errors="coerce")
        if central.isna().any() or lower.isna().any() or upper.isna().any():
            raise ValueError(f"{model} must have central and 95% interval forecasts")
        if not ((lower <= central) & (central <= upper)).all():
            raise ValueError(f"{model} 95% bounds do not contain the central forecast")
        if model == "IHME GBD 2021":
            if subset[["q10", "q90"]].notna().any().any():
                raise ValueError("IHME GBD supplies 95% intervals only; q10/q90 must remain empty")
        else:
            if subset[QUANTILES].isna().any().any():
                raise ValueError(f"{model} must provide all five forecast quantiles")
            values = subset[QUANTILES].to_numpy(dtype=float)
            if (values[:, 1:] < values[:, :-1]).any():
                raise ValueError(f"{model} forecast quantiles cross")


def summarize_milestones(
    forecasts: pd.DataFrame,
    wpp_panel_file: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return cross-country aggregates; do not export country-level IHME rows."""
    panel = pd.read_csv(
        wpp_panel_file,
        usecols=["iso3", "year", "age", "female_exposure_thousands"],
    )
    weights = (
        panel.loc[(panel["year"] == 2023) & panel["age"].between(15, 49)]
        .groupby("iso3", as_index=False)["female_exposure_thousands"].sum()
        .rename(columns={"female_exposure_thousands": "female_exposure_weight"})
    )
    weights["female_exposure_weight"] = pd.to_numeric(
        weights["female_exposure_weight"], errors="coerce"
    )
    if weights.duplicated("iso3").any() or weights["female_exposure_weight"].isna().any():
        raise ValueError("WPP female exposure weights must be unique and nonmissing by ISO3")
    weight_map = weights.set_index("iso3")["female_exposure_weight"]

    summaries: list[dict] = []
    differences: list[dict] = []
    coverage: list[dict] = []
    for year in MILESTONES:
        year_rows = forecasts.loc[forecasts["year"] == year].copy()
        present = set(year_rows["model"].unique())
        expected = MODELS_AT_MILESTONE[year]
        if present != expected:
            raise ValueError(
                f"{year}: expected models {sorted(expected)}, found {sorted(present)}"
            )
        countries_by_model = {
            model: set(year_rows.loc[year_rows["model"] == model, "iso3"].dropna())
            for model in expected
        }
        common = set.intersection(*countries_by_model.values())
        if not common:
            raise ValueError(f"{year}: models have no common country cohort")
        common = sorted(common)
        year_rows = year_rows.loc[year_rows["iso3"].isin(common)].copy()
        missing_weights = sorted(set(common) - set(weight_map.index))
        if missing_weights:
            raise ValueError(f"{year}: missing WPP female exposure weights for {missing_weights[:10]}")
        year_rows["female_exposure_weight"] = year_rows["iso3"].map(weight_map)
        year_rows["weighted_tfr"] = year_rows["median"] * year_rows["female_exposure_weight"]

        total_exposure = float(
            year_rows.loc[year_rows["model"] == sorted(expected)[0], "female_exposure_weight"].sum()
        )
        coverage.append({
            "year": year,
            "comparison": "five-way" if year == 2038 else "three-way",
            "models": ";".join(sorted(expected)),
            "common_countries": len(common),
            "female_exposure_millions": total_exposure / 1000.0,
        })

        for model in sorted(expected):
            block = year_rows.loc[year_rows["model"] == model].copy()
            total_weight = block["female_exposure_weight"].sum()
            summaries.append({
                "year": year,
                "comparison": "five-way" if year == 2038 else "three-way",
                "model": model,
                "origin": ORIGINS[model],
                "common_countries": len(common),
                "mean_country_tfr": float(block["median"].mean()),
                "median_country_tfr": float(block["median"].median()),
                "female_exposure_weighted_tfr": float(block["weighted_tfr"].sum() / total_weight),
                "mean_country_q025": float(block["q025"].mean()),
                "mean_country_q975": float(block["q975"].mean()),
            })

        by_model = {
            model: year_rows.loc[year_rows["model"] == model]
            .set_index("iso3")["median"]
            .reindex(common)
            for model in sorted(expected)
        }
        for model_a, model_b in combinations(sorted(expected), 2):
            delta = by_model[model_a] - by_model[model_b]
            w = weight_map.reindex(common).to_numpy(dtype=float)
            differences.append({
                "year": year,
                "comparison": "five-way" if year == 2038 else "three-way",
                "model_a": model_a,
                "model_b": model_b,
                "common_countries": len(common),
                "mean_country_difference_a_minus_b": float(delta.mean()),
                "median_country_difference_a_minus_b": float(delta.median()),
                "female_exposure_weighted_difference_a_minus_b": float(
                    np.average(delta.to_numpy(dtype=float), weights=w)
                ),
                "mean_absolute_country_difference": float(delta.abs().mean()),
            })

    return (
        pd.DataFrame(summaries).sort_values(["year", "model"]).reset_index(drop=True),
        pd.DataFrame(differences).sort_values(["year", "model_a", "model_b"]).reset_index(drop=True),
        pd.DataFrame(coverage),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecasts", type=Path, required=True)
    parser.add_argument("--observed", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--bayes-dir", type=Path, required=True)
    parser.add_argument(
        "--abm-forecast", type=Path, required=True,
        help="raw ABM output with per-territory TFR calibration source",
    )
    parser.add_argument("--abm-replicates", type=int, required=True)
    parser.add_argument("--agents-per-age", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("reports/longrun"))
    args = parser.parse_args()

    forecasts = pd.read_csv(args.forecasts)
    validate_forecasts(forecasts)
    observed = pd.read_csv(args.observed, usecols=["iso3", "year", "tfr"])
    wpp = pd.read_csv(args.wpp_panel, usecols=["iso3", "year", "age"])
    abm_raw = pd.read_csv(args.abm_forecast)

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
    countries_by_model = forecasts.groupby("model")["iso3"].nunique().to_dict()
    neural_countries = int(countries_by_model.get("NeuralTFR", 0))
    ihme_countries = int(countries_by_model.get("IHME GBD 2021", 0))

    summary, pairwise, coverage = summarize_milestones(forecasts, args.wpp_panel)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.out_dir / "milestone_model_summary.csv", index=False)
    pairwise.to_csv(args.out_dir / "milestone_pairwise_differences.csv", index=False)
    coverage.to_csv(args.out_dir / "milestone_coverage.csv", index=False)
    availability = (
        forecasts.groupby(["model", "origin"]).agg(
            first_year=("year", "min"),
            last_year=("year", "max"),
            forecast_rows=("year", "size"),
            countries=("iso3", "nunique"),
        ).reset_index()
    )
    availability.to_csv(args.out_dir / "forecast_availability.csv", index=False)

    lines = [
        "# Long-run fertility scenario comparison: 2022–2100 (origins 2021 and 2023)",
        "",
        "This is a **scenario comparison**, not a 2100-validated forecast ranking. Five methods are included through 2038: ABM, NeuralTFR, PooledSplineQR, BayesTFR and the IHME GBD 2021 Reference forecast.",
        "",
        "## Model origins and horizons",
        "",
        markdown_table(availability),
        "",
        "- ABM, BayesTFR, NeuralTFR and PooledSplineQR use forecast origin 2023.",
        "- PooledSplineQR is the authors’ pooled spline quantile-regression baseline, imported as a recorded direct forecast from the pinned NeuralTFR repository; it ends in 2038.",
        "- IHME GBD 2021 was published from an origin of 2021; its reference forecast starts in 2022.",
        "- The five-way comparison uses calendar years 2024–2038 on the same country intersection. It is not a same-origin comparison: IHME has a two-year-earlier information cutoff.",
        "- From 2039 through 2100, NeuralTFR and PooledSplineQR are outside their published direct 15-year horizons. The comparison is limited to ABM, BayesTFR and IHME GBD 2021.",
        "",
        "## Scenario assumptions",
        "",
        f"- ABM covers all {len(abm_countries)} WPP territories; {args.abm_replicates} independent stochastic replicates; {args.agents_per_age} latent-state prototypes per single age (pre-R0-03 weighted-event implementation).",
        f"- ABM empirical-TFR calibration: {len(empirical_areas)} territories; HSE RFD all-birth ASFR override: {len(hse_rfd_areas)} ({', '.join(hse_rfd_areas) or 'none'}); WPP-ASFR fallback: {len(fallback_areas)} ({', '.join(fallback_areas) or 'none'}).",
        "- Russian ABM fertility uses HSE RFD all-birth ASFR when supplied; WPP2024 female exposure and mortality qx remain the population and mortality inputs. HSE RFD territory is Russia within borders as of 17 March 2014; this hybrid source definition is not fully boundary-harmonized with WPP2024.",
        "- ABM mortality uses WPP2024 Medium female age-specific qx projections from 2024 onward.",
        "- ABM intervals quantify stochastic simulation variation conditional on fixed priors; they do not include parameter, data-vintage, migration or structural uncertainty.",
        f"- NeuralTFR direct forecast covers {neural_countries} countries and ends in 2038.",
        f"- IHME GBD 2021 Reference forecast maps to {ihme_countries} WPP ISO3 areas. The GBD model reports 95% uncertainty intervals only; no 80% interval is inferred.",
        "- For GBD, the provider's central point estimate is the val field; it is placed in the shared forecast centre column only for schema compatibility and must not be interpreted as an IHME posterior median. Lower and upper are mapped to the 2.5% and 97.5% bounds. Alternative IHME scenarios are not mixed into the Reference baseline.",
        "- Latest empirical TFR year across the source panel: "
        f"{int(latest_observed.max())}; WPP scenario data extend to {latest_wpp}.",
        "",
        "## Common-country milestone summaries",
        "",
        "The table reports mean and median TFR across the common country intersection, plus a female-exposure-weighted mean using WPP2024 female exposure ages 15–49 in 2023. The displayed mean of country lower/upper 95% bounds is a descriptive average of bounds, not a global uncertainty interval.",
        "",
        markdown_table(summary),
        "",
        "## Pairwise scenario differences",
        "",
        "Differences are model A minus model B on the same country cohort. They describe divergence of forecast paths, not forecast error against observed future outcomes.",
        "",
        markdown_table(pairwise),
        "",
        "## IHME source and publication restrictions",
        "",
        "IHME GBD 2021 TFR source file is read from the pinned NeuralTFR checkout; it is not copied into this repository. IHME-derived results in public reports and artifacts are aggregate cross-country summaries only. Separate ABM, NeuralTFR and BayesTFR forecast files may be included, but the raw IHME file and country-year IHME forecast rows are not included in public repository files or Actions artifacts.",
        "",
        'IHME attribution: "Source: Institute for Health Metrics and Evaluation. Used with permission. All rights reserved."',
        "IHME data are used under the non-commercial terms of the IHME user agreement. Do not redistribute the source file or country-year GBD forecast table, and do not imply IHME endorsement.",
        "",
        "## Interpretation",
        "",
        "- The five-way 2038 comparison is calendar-year aligned but not origin-vintage matched. GBD starts from 2021; the other four methods start from 2023. Treat the two-year difference in information cut-off as a material limitation.",
        "- The 2039–2100 comparison includes only ABM, BayesTFR and GBD. NeuralTFR and PooledSplineQR are not extrapolated beyond their direct horizons.",
        "- BayesTFR posterior intervals, IHME GBD 95% uncertainty intervals and ABM stochastic intervals represent different uncertainty constructions and are not directly interchangeable.",
        "- The GBD 2021 forecast is a reference scenario built from its cohort-fertility forecasting framework; it is not a re-run of the IHME model.",
        "- These outputs do not establish which model is more accurate in 2050 or 2100. The comparison is about scenario paths, geographic coverage and uncertainty representation.",
        "- WPP2024 is a current revised historical data vintage. Using values only through 2023 prevents simple future-year leakage but does not recreate exact data vintages available in 2023.",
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
        "- NeuralTFR upstream and pooled spline QR forecasts: https://github.com/FaMori/NeuralTFR/tree/376fb7611a368f9e79d739a36612981cc35e77d7",
        "- Ciganda et al. (2026), NeuralTFR and pooled quantile-regression baselines: https://arxiv.org/abs/2605.23858",
        "- Pinned GBD data file: https://github.com/FaMori/NeuralTFR/tree/376fb7611a368f9e79d739a36612981cc35e77d7/data/raw/gbd2021",
        "- IHME GBD 2021 fertility study: https://doi.org/10.1016/S0140-6736(24)00550-6",
        "- IHME GHDx source record: https://ghdx.healthdata.org/record/ihme-data/global-burden-disease-study-2021-gbd-2021-fertility-1950-2100",
        "- BayesTFR R package: https://cran.r-project.org/package=bayesTFR",
        "- Agent-based model paper: https://doi.org/10.31857/S0869587323010048",
        "",
    ])
    report = "\n".join(lines)
    (args.out_dir / "README.md").write_text(report, encoding="utf-8")
    print(f"Long-run report written to {args.out_dir / 'README.md'}")
    print(f"Aggregate milestone rows: {len(summary)}; models: {sorted(summary.model.unique())}")


if __name__ == "__main__":
    main()
