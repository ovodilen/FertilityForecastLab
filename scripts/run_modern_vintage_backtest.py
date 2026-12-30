#!/usr/bin/env python3
"""Compare ABM and NeuralTFR with pinned official UN WPP BayesTFR vintages."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import urllib.request
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_ihme_gbd import import_gbd
from import_pooled_spline import import_predictions as import_spline_predictions

ORIGIN = 2021
WPP_REPOSITORY = "PPgp/wpp2022"
WPP_COMMIT = "9442c8f8cb3c32937f9a00039830ec50374e329f"
FILES = {
    "central": "tfrprojMed.txt",
    "q10": "tfrproj80l.txt",
    "q90": "tfrproj80u.txt",
    "q025": "tfrproj95l.txt",
    "q975": "tfrproj95u.txt",
}
NEURAL = {
    "y_hat_025": "q025", "y_hat_100": "q10", "y_hat_500": "central",
    "y_hat_900": "q90", "y_hat_975": "q975",
}
QCOLS = ["q025", "q10", "central", "q90", "q975"]
MODELS = ["ABM", "NeuralTFR", "PooledSplineQR", "BayesTFR", "IHME GBD 2021"]


def get_wpp_files(cache: Path, repository: str = WPP_REPOSITORY,
                  commit: str = WPP_COMMIT) -> tuple[dict[str, Path], dict[str, str]]:
    cache.mkdir(parents=True, exist_ok=True)
    paths, hashes = {}, {}
    for key, name in FILES.items():
        path = cache / name
        if not path.exists():
            url = f"https://raw.githubusercontent.com/{repository}/{commit}/data-raw/{name}"
            request = urllib.request.Request(url, headers={"User-Agent": "FertilityForecastLab/1.0"})
            with urllib.request.urlopen(request, timeout=90) as response:
                path.write_bytes(response.read())
        paths[key] = path
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return paths, hashes


def read_wide(path: Path, value: str, years: tuple[int, ...]) -> pd.DataFrame:
    wide = pd.read_csv(path, sep="\t", low_memory=False)
    wide.columns = wide.columns.map(str)
    columns = [str(year) for year in years]
    missing = set(columns) - set(wide.columns)
    if missing:
        raise ValueError(f"{path.name}: missing years {sorted(missing)}")
    long = wide.melt(id_vars="country_code", value_vars=columns,
                     var_name="year", value_name=value)
    long["loc_id"] = pd.to_numeric(long.pop("country_code"), errors="coerce")
    long["year"] = long["year"].astype(int)
    long[value] = pd.to_numeric(long[value], errors="coerce")
    return long.dropna(subset=["loc_id", value]).astype({"loc_id": int})


def import_bayes(paths: dict[str, Path], mapping: pd.DataFrame, years: tuple[int, ...],
                 origin: int, release: str) -> pd.DataFrame:
    frames = [read_wide(paths[key], key, years) for key in FILES]
    result = frames[0]
    for frame in frames[1:]:
        result = result.merge(frame, on=["loc_id", "year"], validate="one_to_one")
    result = result.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    ordered = ((result.q025 <= result.q10) & (result.q10 <= result["central"]) &
               (result["central"] <= result.q90) & (result.q90 <= result.q975))
    if result.empty or not ordered.all():
        raise ValueError(f"Invalid or empty {release} BayesTFR forecast table")
    result["origin"], result["model"], result["release"] = origin, "BayesTFR", release
    return result[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_neural(path: Path, mapping: pd.DataFrame, origin: int) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    required = {"id", "period", "year", "row_set", *NEURAL}
    if required - set(frame.columns):
        raise ValueError(f"NeuralTFR columns missing: {sorted(required - set(frame.columns))}")
    # Do not apply in_balanced: that flag requires the full 15-year target path.
    frame = frame.loc[(frame.period == origin) & (frame.row_set == "test")].copy()
    if frame.empty:
        raise ValueError(f"No NeuralTFR test forecasts for origin={origin}")
    frame["loc_id"] = pd.to_numeric(frame["id"], errors="raise").astype(int)
    frame["year"] = pd.to_numeric(frame["year"], errors="raise").astype(int)
    frame = frame.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    frame = frame.groupby(["iso3", "loc_id", "year"], as_index=False)[list(NEURAL)].median()
    frame = frame.rename(columns=NEURAL)
    frame["origin"], frame["model"] = origin, "NeuralTFR"
    frame["release"] = f"NeuralTFR origin={origin}; 10-seed ensemble"
    ordered = ((frame.q025 <= frame.q10) & (frame.q10 <= frame["central"]) &
               (frame["central"] <= frame.q90) & (frame.q90 <= frame.q975))
    if not ordered.all():
        raise ValueError("NeuralTFR quantiles are not ordered")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_spline(path: Path, wpp_panel_file: Path, origin: int) -> pd.DataFrame:
    """Import the authors' direct pooled spline QR forecast without full-horizon filtering."""
    with tempfile.TemporaryDirectory(prefix="fertility-spline-") as directory:
        frame = import_spline_predictions(
            path,
            wpp_panel_file,
            Path(directory) / "spline.csv",
            include_unbalanced=True,
        )
    frame = frame.loc[frame["origin"].eq(origin)].copy()
    if frame.empty:
        raise ValueError(f"No PooledSplineQR forecasts for origin={origin}")
    frame = frame.rename(columns={"median": "central"})
    frame["release"] = f"PooledSplineQR origin={origin}; recorded upstream forecast"
    ordered = (
        (frame.q025 <= frame.q10)
        & (frame.q10 <= frame["central"])
        & (frame["central"] <= frame.q90)
        & (frame.q90 <= frame.q975)
    )
    if not ordered.all():
        raise ValueError("PooledSplineQR quantiles are not ordered")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_ihme(path: Path, wpp_panel_file: Path) -> pd.DataFrame:
    """Import IHME rows only into memory; the source-country forecast table is never exported."""
    with tempfile.TemporaryDirectory(prefix="fertility-ihme-") as directory:
        frame = import_gbd(
            path,
            wpp_panel_file,
            Path(directory) / "ihme_ephemeral.csv",
            min_mapped_locations=204,
        )
    frame = frame.rename(columns={"median": "central"})
    frame["release"] = "IHME GBD 2021 Reference; origin=2021; val central with 95% bounds"
    frame["model"] = "IHME GBD 2021"
    if frame["q10"].notna().any() or frame["q90"].notna().any():
        raise ValueError("IHME GBD 2021 provides 95% bounds only")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_abm(path: Path, origin: int) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"iso3", "loc_id", "origin", "year", "q025", "q10", "median", "q90", "q975"}
    if required - set(frame.columns):
        raise ValueError(f"ABM columns missing: {sorted(required - set(frame.columns))}")
    frame = frame.loc[frame.origin == origin].copy().rename(columns={"median": "central"})
    frame["model"] = "ABM"
    frame["release"] = f"ABM v0.2; history clipped at origin={origin}"
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def metrics(frame: pd.DataFrame) -> dict:
    actual = frame["tfr"].to_numpy(float)
    central = frame["central"].to_numpy(float)
    error = central - actual
    denominator = np.abs(central) + np.abs(actual)
    smape = np.divide(200 * np.abs(error), denominator,
                      out=np.zeros_like(error), where=denominator != 0)

    def pinball(column: str, tau: float) -> float:
        prediction = frame[column].to_numpy(float)
        if np.isnan(prediction).all():
            return float("nan")
        if not np.isfinite(prediction).all():
            raise ValueError(f"{column} is only partially available in {frame.model.iloc[0]}")
        residual = actual - prediction
        return float(np.maximum(tau * residual, (tau - 1) * residual).mean())

    def winkler(lower_column: str, upper_column: str, alpha: float) -> float:
        lower = frame[lower_column].to_numpy(float)
        upper = frame[upper_column].to_numpy(float)
        if np.isnan(lower).all() and np.isnan(upper).all():
            return float("nan")
        if not np.isfinite(lower).all() or not np.isfinite(upper).all():
            raise ValueError(f"{lower_column}/{upper_column} bounds are partially missing")
        return float((
            upper - lower
            + (2 / alpha) * np.maximum(lower - actual, 0)
            + (2 / alpha) * np.maximum(actual - upper, 0)
        ).mean())

    lower80, upper80 = frame["q10"].to_numpy(float), frame["q90"].to_numpy(float)
    if np.isnan(lower80).all() and np.isnan(upper80).all():
        coverage80 = float("nan")
    elif not np.isfinite(lower80).all() or not np.isfinite(upper80).all():
        raise ValueError("80% interval bounds are only partially available")
    else:
        coverage80 = 100 * np.mean((actual >= lower80) & (actual <= upper80))

    return {
        "n_cells": len(frame),
        "n_countries": frame.iso3.nunique(),
        "MAE": np.abs(error).mean(),
        "RMSE": np.sqrt(np.mean(error ** 2)),
        "sMAPE_pct": smape.mean(),
        "bias": error.mean(),
        "pinball025": pinball("q025", .025),
        "pinball10": pinball("q10", .10),
        "pinball50": pinball("central", .50),
        "pinball90": pinball("q90", .90),
        "pinball975": pinball("q975", .975),
        "coverage80_pct": coverage80,
        "coverage95_pct": 100 * np.mean((actual >= frame.q025) & (actual <= frame.q975)),
        "winkler80": winkler("q10", "q90", .20),
        "winkler95": winkler("q025", "q975", .05),
    }

def score_window(predictions: pd.DataFrame, observed: pd.DataFrame, weights: pd.DataFrame,
                 years: list[int], name: str) -> tuple[pd.DataFrame, pd.DataFrame, dict, pd.DataFrame]:
    observed_keys = set(map(tuple, observed.loc[
        observed.year.isin(years), ["iso3", "year"]
    ].drop_duplicates().itertuples(index=False, name=None)))
    part = predictions.loc[predictions.year.isin(years)].merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one")
    keys = {
        model: set(map(tuple, part.loc[part.model == model, ["iso3", "year"]].to_numpy()))
        for model in MODELS
    }
    common = set.intersection(*(keys[model] for model in MODELS))
    if not common:
        raise ValueError(f"No common country-year cohort for {name}")
    coverage_rows = []
    for iso3, year in sorted(observed_keys):
        available = {model: (iso3, year) in keys[model] for model in MODELS}
        coverage_rows.append({
            "window": name,
            "iso3": iso3,
            "year": int(year),
            "has_abm_forecast": available["ABM"],
            "has_neuraltfr_forecast": available["NeuralTFR"],
            "has_pooled_spline_qr_forecast": available["PooledSplineQR"],
            "has_bayestfr_forecast": available["BayesTFR"],
            "has_ihme_gbd_forecast": available["IHME GBD 2021"],
            "missing_models": ";".join(model for model in MODELS if not available[model]),
            "in_common_cohort": (iso3, year) in common,
        })
    coverage = pd.DataFrame(coverage_rows)
    cohort = pd.DataFrame(sorted(common), columns=["iso3", "year"])
    part = part.merge(cohort, on=["iso3", "year"], validate="many_to_one")
    score_rows, country_rows = [], []
    for model in MODELS:
        block = part.loc[part.model == model].copy()
        row = metrics(block) | {"model": model, "window": name}
        block = block.merge(weights, on="iso3", how="left", validate="many_to_one")
        if block.exposure_weight.isna().any():
            raise ValueError("Missing female population exposure weights for evaluated countries")
        row["exposure_weighted_MAE"] = np.average(
            np.abs(block["central"] - block.tfr), weights=block.exposure_weight)
        score_rows.append(row)
        for iso3, country in block.groupby("iso3"):
            country_rows.append(metrics(country) | {"model": model, "window": name, "iso3": iso3})
    summary = {
        "window": name,
        "years": years,
        "n_observed_cells": len(observed_keys),
        "n_cells": len(common),
        "n_excluded_observed_cells": len(observed_keys - common),
        "n_countries": cohort.iso3.nunique(),
        "available_cells_by_model": {model: len(keys[model]) for model in MODELS},
        "countries_by_year": cohort.groupby("year").iso3.nunique().to_dict(),
    }
    return pd.DataFrame(score_rows), pd.DataFrame(country_rows), summary, coverage


def pairwise(country: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(20261229)
    rows = []
    metrics_to_compare = ("MAE", "RMSE", "sMAPE_pct", "winkler80", "winkler95")
    for window, part in country.groupby("window"):
        for metric in metrics_to_compare:
            wide = part.pivot(index="iso3", columns="model", values=metric)
            for model_a, model_b in combinations(MODELS, 2):
                if model_a not in wide or model_b not in wide:
                    continue
                paired = wide[[model_a, model_b]].dropna()
                if len(paired) < 2:
                    continue
                difference = (paired[model_a] - paired[model_b]).to_numpy(float)
                samples = rng.integers(0, len(difference), size=(5000, len(difference)))
                bootstrap = difference[samples].mean(axis=1)
                try:
                    p_value = wilcoxon(difference, zero_method="wilcox").pvalue
                except ValueError:
                    p_value = 1.0
                rows.append({
                    "window": window,
                    "metric": metric,
                    "model_a": model_a,
                    "model_b": model_b,
                    "n_countries": len(difference),
                    "mean_country_difference_A_minus_B": difference.mean(),
                    "bootstrap_ci95_low": np.quantile(bootstrap, .025),
                    "bootstrap_ci95_high": np.quantile(bootstrap, .975),
                    "p_raw": p_value,
                })
    result = pd.DataFrame(rows)
    if not result.empty:
        order = np.argsort(result.p_raw.to_numpy())
        adjusted, running = np.empty(len(result)), 0.0
        for rank, index in enumerate(order):
            running = max(running, (len(result) - rank) * result.iloc[index].p_raw)
            adjusted[index] = min(1.0, running)
        result["p_holm"] = adjusted
    return result

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abm", type=Path, required=True)
    parser.add_argument("--neural", type=Path, required=True)
    parser.add_argument("--panel", type=Path, default=Path("data/processed/wpp2024_fertility_age.csv.gz"))
    parser.add_argument("--observed", type=Path, default=Path("data/processed/empirical_tfr.csv"))
    parser.add_argument("--outdir", type=Path, default=Path("reports/modern-backtest"))
    parser.add_argument("--cache", type=Path, default=Path(".cache/wpp-vintage"))
    parser.add_argument("--abm-replicates", type=int, default=100)
    parser.add_argument("--origin", type=int, default=ORIGIN)
    parser.add_argument("--wpp-repository", default=WPP_REPOSITORY)
    parser.add_argument("--wpp-commit", default=WPP_COMMIT)
    parser.add_argument("--release", default="WPP2022")
    parser.add_argument("--years", type=int, nargs="+", default=[2022, 2023, 2024, 2025])
    parser.add_argument("--primary-years", type=int, nargs="+", default=[2022, 2023])
    args = parser.parse_args()

    mapping = pd.read_csv(args.panel, usecols=["loc_id", "iso3"])
    mapping["loc_id"] = pd.to_numeric(mapping.loc_id, errors="coerce")
    mapping["iso3"] = mapping.iso3.astype("string").str.strip()
    mapping = mapping.dropna()
    if (mapping.groupby("loc_id").iso3.nunique() > 1).any():
        raise ValueError("WPP loc_id/ISO3 mapping has conflicting codes")
    mapping = mapping.drop_duplicates("loc_id")

    wpp_files, hashes = get_wpp_files(args.cache, args.wpp_repository, args.wpp_commit)
    forecasts = pd.concat([
        import_abm(args.abm, args.origin),
        import_neural(args.neural, mapping, args.origin),
        import_bayes(wpp_files, mapping, tuple(args.years), args.origin, args.release),
    ], ignore_index=True)

    observed = pd.read_csv(args.observed)
    if "is_observed" in observed:
        observed = observed.loc[
            observed.is_observed.astype(str).str.lower().isin(["true", "1"])
        ]
    observed = observed.loc[
        (observed.year > args.origin) & observed.year.isin(args.years),
        ["iso3", "year", "tfr"],
    ]
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    observed = observed.dropna().groupby(["iso3", "year"], as_index=False).tfr.median()
    if observed.empty:
        raise ValueError(f"No observed TFR after origin={args.origin} in {args.years}")
    available = sorted(observed.year.unique().tolist())
    primary = [year for year in args.primary_years if year in available]
    sparse = [year for year in args.years if year in available and year not in primary]
    windows = {
        "primary": primary,
        "extended": [year for year in args.years if year in available],
        "sparse": sparse,
    }

    panel = pd.read_csv(args.panel, usecols=[
        "iso3", "year", "age", "female_exposure_thousands"
    ])
    weights = (
        panel.loc[(panel.year == args.origin) & panel.age.between(15, 49)]
        .groupby("iso3", as_index=False).female_exposure_thousands.sum()
        .rename(columns={"female_exposure_thousands": "exposure_weight"})
    )

    score_frames, country_frames, coverage_frames, summaries = [], [], [], []
    for name, years in windows.items():
        if years:
            scores, countries, summary, coverage = score_window(
                forecasts, observed, weights, years, name
            )
            score_frames.append(scores)
            country_frames.append(countries)
            coverage_frames.append(coverage)
            summaries.append(summary)
    for year in available:
        scores, countries, summary, coverage = score_window(
            forecasts, observed, weights, [year], f"year_{year}"
        )
        score_frames.append(scores)
        country_frames.append(countries)
        coverage_frames.append(coverage)
        summaries.append(summary)

    scores = pd.concat(score_frames, ignore_index=True)
    countries = pd.concat(country_frames, ignore_index=True)
    coverage = pd.concat(coverage_frames, ignore_index=True)
    pairs = pairwise(countries)
    counts = observed.groupby("year", as_index=False).agg(
        countries=("iso3", "nunique"), rows=("tfr", "size")
    )

    args.outdir.mkdir(parents=True, exist_ok=True)
    scores.to_csv(args.outdir / "scores_by_window.csv", index=False)
    countries.to_csv(args.outdir / "country_scores.csv", index=False)
    coverage.to_csv(args.outdir / "coverage_by_country_year.csv", index=False)
    pairs.to_csv(args.outdir / "paired_country_bootstrap.csv", index=False)
    counts.to_csv(args.outdir / "observed_coverage.csv", index=False)
    forecasts.to_csv(args.outdir / "forecasts_all_models.csv", index=False)
    manifest = {
        "origin": args.origin,
        "WPP_repository": args.wpp_repository,
        "WPP_commit": args.wpp_commit,
        "WPP_release": args.release,
        "WPP_point_functional": "mean trajectory" if args.release == "WPP2024" else "median trajectory",
        "WPP_sha256": hashes,
        "NeuralTFR_commit": "376fb7611a368f9e79d739a36612981cc35e77d7",
        "ABM_replicates": args.abm_replicates,
        "ABM_agents_per_age": 32,
        "ABM_central_functional": "median of stochastic simulation replicates",
        "observed_countries_by_year": counts.set_index("year").countries.to_dict(),
        "cohorts": summaries,
        "vintage_note": (
            f"NeuralTFR and ABM use current historical series cut off at {args.origin}, "
            f"not frozen {args.origin} input vintages. BayesTFR is the published {args.release} vintage."
        ),
    }
    (args.outdir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Современный backtest TFR: ABM vs NeuralTFR vs BayesTFR",
        "",
        f"Origin — {args.origin}; WPP release — {args.release}; первичное окно — {primary}.",
        f"Центральный прогноз BayesTFR: {'mean' if args.release == 'WPP2024' else 'median'} trajectory.",
        f"NeuralTFR: {forecasts.loc[forecasts.model == 'NeuralTFR', 'release'].iloc[0]}.",
        f"ABM v0.2: {args.abm_replicates} реплик, 32 агента на возраст.",
        "",
        "## Метрики на общей выборке",
        "",
        "| Окно | Модель | Стран | Ячеек | MAE | RMSE | sMAPE | Покрытие 80% | Покрытие 95% | Winkler 80 | Взвешенный MAE |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in scores.sort_values(["window", "model"]).itertuples(index=False):
        lines.append(
            f"| {row.window} | {row.model} | {row.n_countries} | {row.n_cells} | "
            f"{row.MAE:.4f} | {row.RMSE:.4f} | {row.sMAPE_pct:.2f}% | "
            f"{row.coverage80_pct:.1f}% | {row.coverage95_pct:.1f}% | "
            f"{row.winkler80:.4f} | {row.exposure_weighted_MAE:.4f} |"
        )
    lines += [
        "",
        "## Аудит общей выборки",
        "",
        "| Окно | Фактических ячеек | ABM с фактом | NeuralTFR с фактом | BayesTFR с фактом | Общих ячеек | Исключено |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for summary in summaries:
        available_cells = summary["available_cells_by_model"]
        lines.append(
            f"| {summary['window']} | {summary['n_observed_cells']} | "
            f"{available_cells['ABM']} | {available_cells['NeuralTFR']} | "
            f"{available_cells['BayesTFR']} | {summary['n_cells']} | "
            f"{summary['n_excluded_observed_cells']} |"
        )
    lines += [
        "",
        "coverage_by_country_year.csv records every observed country-year in each evaluation window and the availability of each model forecast. The missing_models and in_common_cohort columns explain every exclusion.",
        "",
        "## Доступные фактические данные",
        "",
        "| Год | Стран | Строк |",
        "|---:|---:|---:|",
    ]
    for row in counts.itertuples(index=False):
        lines.append(f"| {row.year} | {row.countries} | {row.rows} |")
    lines += [
        "",
        "## Парные страновые сравнения MAE",
        "",
        "Разность — средняя страновая MAE модели A минус модели B; отрицательное значение лучше для A. Интервалы — bootstrap по странам.",
        "",
        "| Окно | Сравнение | A − B | 95% bootstrap CI | Holm p |",
        "|---|---|---:|---:|---:|",
    ]
    for row in pairs.loc[pairs.metric == "MAE"].itertuples(index=False):
        lines.append(
            f"| {row.window} | {row.model_a} − {row.model_b} | "
            f"{row.mean_country_difference_A_minus_B:+.4f} | "
            f"[{row.bootstrap_ci95_low:+.4f}; {row.bootstrap_ci95_high:+.4f}] | {row.p_holm:.4g} |"
        )
    lines += [
        "",
        "Показанные 95% bootstrap CI — точечные, без поправки на множественные сравнения. Holm p корректирует единое семейство из всех сгенерированных парных тестов (все окна, четыре метрики и три пары моделей); поэтому точечный CI, не содержащий ноль, может сочетаться с незначимым Holm p. Единица ресэмплинга — страна, а не отдельная country-year строка.",
        "",
        "## Ограничения",
        "",
        "1. Это pseudo-real-time backtest: NeuralTFR и ABM не используют значения после origin, но исторические ряды взяты из современных баз и могли быть пересмотрены после origin. Только BayesTFR — исходный опубликованный винтаж UN.",
        "2. Основной вывод строится на primary window. Годы с малым числом фактических наблюдений вынесены в отдельное sparse window.",
        "3. Интервалы моделей имеют разную природу: ABM использует квантили 100 симуляционных реплик, NeuralTFR — покомпонентную медиану квантилей 10 seed-прогнозов, BayesTFR — опубликованное распределение WPP. Центральные прогнозы также различаются (медиана ABM, медиана seed-прогнозов NeuralTFR, средняя траектория WPP2024). Это ограничивает прямую интерпретацию сравнения интервалов.",
        "4. Интервалы ABM отражают случайность симуляций при фиксированных поведенческих параметрах и не включают параметрическую/структурную неопределённость. При 100 репликах хвостовые квантили 2,5% и 97,5% имеют заметную Monte Carlo погрешность; их покрытие нельзя считать эквивалентом posterior intervals BayesTFR.",
        "5. Взвешенный MAE использует female exposure ages 15–49 на год origin как веса; основной MAE остаётся невзвешенным средним по странам.",
        "6. Для строго vintage-matched теста нужно восстановить входные винтажи origin-года для ASFR, экспозиций и mortality и переобучить ABM/NeuralTFR на них.",
        "",
        f"{args.release} source: {args.wpp_repository}@{args.wpp_commit}. NeuralTFR source: 376fb7611a368f9e79d739a36612981cc35e77d7. SHA-256 исходных файлов — в manifest.json.",
        "",
    ]
    report = "\n".join(lines)
    (args.outdir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
