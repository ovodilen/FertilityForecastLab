"""Common scoring for point and probabilistic TFR forecasts."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .metrics import mae, rmse, smape, interval_coverage, interval_score, pinball_loss

FORECAST_COLUMNS = {"model", "iso3", "origin", "year", "median", "q025", "q10", "q90", "q975"}


def evaluate_forecasts(observed: pd.DataFrame, forecasts: pd.DataFrame, common_only: bool = True) -> pd.DataFrame:
    required_obs = {"iso3", "year", "tfr"}
    if required_obs - set(observed.columns):
        raise ValueError(f"observed panel lacks {sorted(required_obs - set(observed.columns))}")
    if FORECAST_COLUMNS - set(forecasts.columns):
        raise ValueError(f"forecast file lacks {sorted(FORECAST_COLUMNS - set(forecasts.columns))}")
    # Several surveys/sources can report TFR for the same country-year.
    # Use the same annual median convention as the NeuralTFR panel builder.
    annual_observed = (observed[list(required_obs)].dropna(subset=["tfr"])
                       .groupby(["iso3", "year"], as_index=False)["tfr"].median())
    merged = forecasts.merge(annual_observed, on=["iso3", "year"], how="inner",
                             validate="many_to_one")
    merged = merged.dropna(subset=["tfr", "median"])
    if merged.empty:
        raise ValueError("no common observed outcomes matched the forecast file")
    if common_only:
        # Score every model on identical country-origin-year cells. Without
        # this intersection, broad models appear to have different populations
        # and their summary errors are not directly comparable.
        cell_keys = ["iso3", "origin", "year"]
        available = {
            model: set(map(tuple, part[cell_keys].itertuples(index=False, name=None)))
            for model, part in merged.groupby("model")
        }
        common_cells = set.intersection(*available.values())
        if not common_cells:
            raise ValueError("models have no common observed country-origin-year cells")
        common_index = pd.MultiIndex.from_tuples(sorted(common_cells), names=cell_keys)
        merged = merged.set_index(cell_keys).loc[common_index].reset_index()
    rows = []
    for (model, origin), group in merged.groupby(["model", "origin"]):
        row = {"model": model, "origin": int(origin), "n_country_years": len(group),
               "n_countries": group["iso3"].nunique(),
               "MAE": mae(group["tfr"], group["median"]),
               "RMSE": rmse(group["tfr"], group["median"]),
               "sMAPE_pct": smape(group["tfr"], group["median"]),
               "coverage_80": interval_coverage(group["tfr"], group["q10"], group["q90"]),
               "coverage_95": interval_coverage(group["tfr"], group["q025"], group["q975"]),
               "interval_score_80": interval_score(group["tfr"], group["q10"], group["q90"], 0.20),
               "interval_score_95": interval_score(group["tfr"], group["q025"], group["q975"], 0.05)}
        row["pinball_10"] = pinball_loss(group["tfr"], group["q10"], 0.10)
        row["pinball_50"] = pinball_loss(group["tfr"], group["median"], 0.50)
        row["pinball_90"] = pinball_loss(group["tfr"], group["q90"], 0.90)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["origin", "model"]).reset_index(drop=True)


def evaluate_to_files(observed_path: Path, forecast_path: Path, out_dir: Path) -> pd.DataFrame:
    observed = pd.read_csv(observed_path)
    forecasts = pd.read_csv(forecast_path)
    scores = evaluate_forecasts(observed, forecasts, common_only=True)
    available_scores = evaluate_forecasts(observed, forecasts, common_only=False)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    scores.to_csv(out_dir / "scores_by_model_origin.csv", index=False)
    available_scores.to_csv(out_dir / "scores_all_available_by_model_origin.csv", index=False)
    return scores
