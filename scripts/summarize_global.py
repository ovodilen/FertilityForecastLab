#!/usr/bin/env python3
"""Summarize a full-country common-cohort rolling-origin benchmark."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from fertility_lab.metrics import interval_coverage, interval_score, mae, pinball_loss, rmse, smape


EXPECTED_MODELS = {"ABM-reconstruction", "NeuralTFR", "PooledSplineQR", "BayesTFR"}
EXPECTED_ORIGINS = {1995, 2000, 2006}


def matched_forecasts(observed: pd.DataFrame, forecasts: pd.DataFrame) -> pd.DataFrame:
    """Return observed forecast cells only when all required models/origins survive."""
    required_observed = {"iso3", "year", "tfr"}
    required_forecasts = {
        "model", "iso3", "origin", "year", "median", "q025", "q10", "q90", "q975"
    }
    missing_observed = required_observed - set(observed.columns)
    missing_forecasts = required_forecasts - set(forecasts.columns)
    if missing_observed:
        raise ValueError(f"observed panel lacks {sorted(missing_observed)}")
    if missing_forecasts:
        raise ValueError(f"forecast input lacks {sorted(missing_forecasts)}")

    actual_models = set(forecasts["model"].dropna().unique())
    if actual_models != EXPECTED_MODELS:
        raise ValueError(
            f"global backtest requires exactly {sorted(EXPECTED_MODELS)}; "
            f"found {sorted(actual_models)}"
        )
    for model in sorted(EXPECTED_MODELS):
        origins = set(forecasts.loc[forecasts["model"] == model, "origin"].astype(int))
        if origins != EXPECTED_ORIGINS:
            raise ValueError(
                f"{model} must have origins {sorted(EXPECTED_ORIGINS)}; "
                f"found {sorted(origins)}"
            )

    annual_observed = (
        observed.dropna(subset=["tfr"])
        .groupby(["iso3", "year"], as_index=False)["tfr"].median()
    )
    merged = forecasts.merge(
        annual_observed, on=["iso3", "year"], how="inner", validate="many_to_one"
    )
    matched_models = set(merged["model"].unique())
    if matched_models != EXPECTED_MODELS:
        counts = merged.groupby("model").size().to_dict()
        raise ValueError(
            "observed outcomes did not match every required model; "
            f"matched rows by model={counts}"
        )
    return merged


def common_evaluation_cells(merged: pd.DataFrame) -> set[tuple]:
    """Return shared forecast cells only if every required origin survives."""
    model_cells = {
        model: set(map(tuple, merged.loc[merged["model"] == model,
                                         ["iso3", "origin", "year"]].itertuples(index=False, name=None)))
        for model in EXPECTED_MODELS
    }
    common = set.intersection(*(model_cells[model] for model in sorted(EXPECTED_MODELS)))
    if not common:
        raise ValueError("the four models have no common observed country-origin-year cells")
    common_origins = {int(cell[1]) for cell in common}
    if common_origins != EXPECTED_ORIGINS:
        raise ValueError(
            f"common evaluation cohort must contain all origins {sorted(EXPECTED_ORIGINS)}; "
            f"found {sorted(common_origins)}"
        )
    return common


def pooled_metrics(group: pd.DataFrame) -> dict:
    y = group['tfr'].to_numpy(dtype=float)
    median = group['median'].to_numpy(dtype=float)
    q10 = group['q10'].to_numpy(dtype=float)
    q90 = group['q90'].to_numpy(dtype=float)
    q025 = group['q025'].to_numpy(dtype=float)
    q975 = group['q975'].to_numpy(dtype=float)
    return {
        'country_years': len(group), 'countries': group['iso3'].nunique(),
        'MAE': mae(y, median), 'RMSE': rmse(y, median), 'sMAPE_pct': smape(y, median),
        'coverage_80': interval_coverage(y, q10, q90),
        'coverage_95': interval_coverage(y, q025, q975),
        'interval_score_80': interval_score(y, q10, q90, .20),
        'interval_score_95': interval_score(y, q025, q975, .05),
        'pinball_10': pinball_loss(y, q10, .10),
        'pinball_50': pinball_loss(y, median, .50),
        'pinball_90': pinball_loss(y, q90, .90),
    }


def md_table(frame: pd.DataFrame) -> str:
    if frame.empty:
        return 'No rows.'
    values = [[f'{v:.4f}' if isinstance(v, (float, np.floating)) else str(v)
               for v in row] for row in frame.itertuples(index=False, name=None)]
    columns = list(frame.columns)
    widths = [max(len(str(column)), *(len(row[i]) for row in values))
              for i, column in enumerate(columns)]
    lines = [
        '| ' + ' | '.join(str(c).ljust(widths[i]) for i, c in enumerate(columns)) + ' |',
        '| ' + ' | '.join('-' * w for w in widths) + ' |',
    ]
    lines.extend('| ' + ' | '.join(v.ljust(widths[i]) for i, v in enumerate(row)) + ' |'
                 for row in values)
    return '\n'.join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observed', type=Path, required=True)
    parser.add_argument('--forecasts', type=Path, required=True)
    parser.add_argument('--scores-by-origin', type=Path, required=True)
    parser.add_argument('--scores-available', type=Path, required=True)
    parser.add_argument('--paired', type=Path, required=True)
    parser.add_argument('--abm', type=Path, required=True)
    parser.add_argument('--wpp-panel', type=Path, required=True)
    parser.add_argument('--replicates', type=int, default=10)
    parser.add_argument('--agents-per-age', type=int, default=32)
    parser.add_argument('--out-dir', type=Path, default=Path('reports/global-backtest'))
    args = parser.parse_args()

    observed = pd.read_csv(args.observed, usecols=['iso3', 'year', 'tfr'])
    forecasts = pd.read_csv(args.forecasts)
    scores_by_origin = pd.read_csv(args.scores_by_origin)
    scores_available = pd.read_csv(args.scores_available)
    paired = pd.read_csv(args.paired)
    abm = pd.read_csv(args.abm)
    wpp = pd.read_csv(args.wpp_panel, usecols=['iso3', 'year', 'age'])

    merged = matched_forecasts(observed, forecasts)
    common = common_evaluation_cells(merged)
    keys = ['iso3', 'origin', 'year']
    common_index = pd.MultiIndex.from_tuples(sorted(common), names=keys)
    common_frame = merged.set_index(keys).loc[common_index].reset_index()

    pooled = pd.DataFrame([
        {'model': model, **pooled_metrics(group)}
        for model, group in common_frame.groupby('model')
    ]).sort_values('MAE')
    by_country = pd.DataFrame([
        {'model': model, 'iso3': iso3, **pooled_metrics(group)}
        for (model, iso3), group in common_frame.groupby(['model', 'iso3'])
    ])
    counts = forecasts.groupby('model').agg(
        forecast_rows=('year', 'size'), available_countries=('iso3', 'nunique'),
        first_year=('year', 'min'), last_year=('year', 'max')
    ).reset_index()
    common_countries = sorted(common_frame.iso3.unique())
    abm_countries = sorted(abm.iso3.unique())
    skipped = sorted(set(wpp.iso3.dropna().unique()) - set(abm_countries))
    if "tfr_calibration_source" not in abm.columns:
        raise ValueError("ABM forecasts must record tfr_calibration_source")
    sources_by_area = abm.groupby("iso3")["tfr_calibration_source"].agg(lambda values: set(values))
    fallback_areas = sorted(
        area for area, sources in sources_by_area.items() if "wpp_asfr_fallback" in sources
    )
    empirical_areas = sorted(
        area for area, sources in sources_by_area.items() if "empirical_tfr" in sources
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    pooled.to_csv(args.out_dir / 'pooled_common_cohort.csv', index=False)
    by_country.to_csv(args.out_dir / 'country_scores.csv', index=False)
    counts.to_csv(args.out_dir / 'forecast_coverage.csv', index=False)

    lines = [
        '# Full-country historical fertility benchmark',
        '',
        'This archived report compares the pre-R0-03 weighted-representative ABM v0.2 with the recorded NeuralTFR, pooled spline quantile-regression and BayesTFR forecasts. It is an origin-cut backtest using current revised historical source vintages, not a fully archived real-time-vintage backtest.',
        '',
        '## Experiment',
        '',
        f'- Forecast origins: {", ".join(map(str, sorted(common_frame.origin.unique())))}.',
        '- Forecast horizon: 15 years at each origin.',
        f'- ABM runs: {len(abm_countries)} WPP ISO3 areas, {args.replicates} independent replicates, {args.agents_per_age} latent-state prototypes per age (pre-R0-03 weighted-event implementation).',
        f'- Common observed evaluation cohort: {len(common_countries)} countries, {len(common)} country-origin-year cells.',
        '- Only observed empirical TFR outcomes are scored; model comparisons use identical cells.',
        '- NeuralTFR, PooledSplineQR and BayesTFR are recorded upstream forecasts, not fresh re-estimations in this workflow.',
        '',
        '## Coverage by model',
        '',
        md_table(counts),
        '',
        '## Pooled results on the common cohort',
        '',
        md_table(pooled),
        '',
        '## Scores by forecast origin',
        '',
        md_table(scores_by_origin),
        '',
        '## Full-coverage scores (descriptive; not directly comparable)',
        '',
        md_table(scores_available),
        '',
        '## Country-level model errors',
        '',
        'See country_scores.csv for each model and country, with MAE/RMSE/sMAPE and interval scores.',
        '',
        '## Country-paired comparison',
        '',
        md_table(paired),
        '',
        '## ABM coverage and omitted uncertainty',
        '',
        f'- WPP territories with ABM forecasts: {len(abm_countries)}; omitted: {len(skipped)}.',
        f'- Territories calibrated to observed empirical TFR: {len(empirical_areas)}.',
        f'- Territories using uncalibrated WPP-ASFR fallback: {len(fallback_areas)} ({", ".join(fallback_areas) or "none"}).',
        '- ABM intervals in this archived run quantify stochastic weighted-representative events conditional on fixed latent priors and model structure; they are not intervals from the R0-03 person-count candidate.',
        '- Behavioural coefficient, data-vintage, migration and structural uncertainty are not yet integrated.',
        '- The ABM omits male/couple matching, detailed kinship networks and international migration.',
        '',
        '## Interpretation',
        '',
        '- The ranking is based on the exact common cohort only. Full-coverage scores are descriptive and not directly comparable.',
        '- Five-country pilot results are superseded for broad assessment by this full-country run.',
        '- A lower point error does not alone establish statistical superiority; use the country-cluster bootstrap intervals and Holm-adjusted tests.',
        '- The ABM is a fertility-focused reconstruction, not the original authors\' full 193-country digital twin.',
        '',
        '## Provenance',
        '',
        '- NeuralTFR and pooled spline QR forecasts are from pinned commit 376fb7611a368f9e79d739a36612981cc35e77d7.',
        '- Ciganda et al. (2026), NeuralTFR and pooled quantile-regression baselines: https://arxiv.org/abs/2605.23858.',
        '- WPP2024 and 19 January 2026 Togo exposure correction: https://population.un.org/wpp/',
        '- NeuralTFR: https://github.com/FaMori/NeuralTFR',
        '- BayesTFR: https://cran.r-project.org/package=bayesTFR',
        '- Makarov et al. (2023): https://doi.org/10.31857/S0869587323010048',
        '',
    ]
    (args.out_dir / 'README.md').write_text('\n'.join(lines), encoding='utf-8')
    print(f'Common evaluation cohort: {len(common_countries)} countries, {len(common)} cells')
    print(md_table(pooled))


if __name__ == '__main__':
    main()