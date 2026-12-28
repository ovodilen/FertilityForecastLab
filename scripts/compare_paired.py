#!/usr/bin/env python3
"""Country-paired bootstrap and Holm-adjusted comparisons of model losses."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from fertility_lab.metrics import interval_score, pinball_loss, smape


def holm_adjust(p_values: list[float]) -> np.ndarray:
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    adjusted = np.empty_like(p)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (len(p) - rank) * p[idx])
        adjusted[idx] = min(1.0, running)
    return adjusted


def compare_paired(observed: pd.DataFrame, forecasts: pd.DataFrame, seed: int = 20261229,
                   resamples: int = 5000) -> pd.DataFrame:
    obs = (observed[["iso3", "year", "tfr"]].dropna(subset=["tfr"])
           .groupby(["iso3", "year"], as_index=False)["tfr"].median())
    merged = forecasts.merge(obs, on=["iso3", "year"], how="inner", validate="many_to_one")
    required = {"model", "iso3", "origin", "median", "q10", "q90", "q025", "q975", "tfr"}
    missing = required - set(merged.columns)
    if missing:
        raise ValueError(f"Input is missing columns: {sorted(missing)}")
    merged = merged.dropna(subset=["median", "q10", "q90", "q025", "q975", "tfr"])
    if merged.empty:
        raise ValueError("No observed forecast outcomes matched")
    if merged.duplicated(["model", "iso3", "origin", "year"]).any():
        raise ValueError("Forecasts must be unique by model, ISO3, origin and year")
    loss_names = ["abs_error", "smape_pct", "pinball_50", "winkler_80", "winkler_95"]
    merged["abs_error"] = (merged["median"] - merged["tfr"]).abs()
    merged["smape_pct"] = [smape([y], [p]) for y, p in zip(merged["tfr"], merged["median"])]
    merged["pinball_50"] = [pinball_loss([y], [p], .5) for y, p in zip(merged["tfr"], merged["median"])]
    merged["winkler_80"] = [interval_score([y], [lo], [hi], .2)
                             for y, lo, hi in zip(merged["tfr"], merged["q10"], merged["q90"])]
    merged["winkler_95"] = [interval_score([y], [lo], [hi], .05)
                             for y, lo, hi in zip(merged["tfr"], merged["q025"], merged["q975"])]

    index = ["iso3", "origin", "year"]
    available = {model: set(map(tuple, part[index].itertuples(index=False, name=None)))
                 for model, part in merged.groupby("model")}
    common_cells = set.intersection(*available.values())
    if not common_cells:
        raise ValueError("The models have no common observed country-origin-year cells")
    common_index = pd.MultiIndex.from_tuples(sorted(common_cells), names=index)
    merged = merged.set_index(index).loc[common_index].reset_index()
    country = merged.groupby(["model", "iso3"], as_index=False)[loss_names].mean()
    model_names = sorted(country.model.unique())
    if len(model_names) < 2:
        raise ValueError("At least two model names are needed for paired comparisons")
    rng = np.random.default_rng(seed)
    rows = []
    for metric in loss_names:
        pivot = country.pivot(index="iso3", columns="model", values=metric).dropna()
        for i, first in enumerate(model_names):
            for second in model_names[i + 1:]:
                diff = (pivot[first] - pivot[second]).to_numpy()
                if len(diff) < 2:
                    continue
                boot = np.empty(resamples)
                for j in range(resamples):
                    boot[j] = np.mean(rng.choice(diff, size=len(diff), replace=True))
                low, high = np.quantile(boot, [.025, .975])
                p = float(wilcoxon(diff).pvalue) if np.any(diff != 0) else 1.0
                rows.append({"metric": metric, "model_a": first, "model_b": second,
                             "mean_loss_a": float(pivot[first].mean()),
                             "mean_loss_b": float(pivot[second].mean()),
                             "mean_difference_a_minus_b": float(diff.mean()),
                             "bootstrap_95_low": float(low), "bootstrap_95_high": float(high),
                             "p_raw": p, "n_countries": int(len(diff)),
                             "n_common_country_origin_years": len(common_cells)})
    result = pd.DataFrame(rows)
    if not result.empty:
        result["p_holm"] = np.nan
        for _, idx in result.groupby("metric").groups.items():
            result.loc[idx, "p_holm"] = holm_adjust(result.loc[idx, "p_raw"].tolist())
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--forecasts", type=Path, default=Path("forecasts/all_models.csv"))
    parser.add_argument("--out", type=Path, default=Path("reports/paired_comparisons.csv"))
    parser.add_argument("--resamples", type=int, default=5000)
    args = parser.parse_args()
    result = compare_paired(pd.read_csv(args.observed), pd.read_csv(args.forecasts), resamples=args.resamples)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.out, index=False)
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()
