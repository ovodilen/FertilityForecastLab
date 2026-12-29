#!/usr/bin/env python3
"""Compare ABM and NeuralTFR with a pinned official UN WPP BayesTFR vintage."""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ORIGIN = 2021
WPP_REPOSITORY = "PPgp/wpp2022"
WPP_COMMIT = "9442c8f8cb3c32937f9a00039830ec50374e329f"
FILES = {"central": "tfrprojMed.txt", "q10": "tfrproj80l.txt", "q90": "tfrproj80u.txt",
         "q025": "tfrproj95l.txt", "q975": "tfrproj95u.txt"}
NEURAL = {"y_hat_025": "q025", "y_hat_100": "q10", "y_hat_500": "central",
          "y_hat_900": "q90", "y_hat_975": "q975"}
QCOLS = ["q025", "q10", "central", "q90", "q975"]
MODELS = ["ABM", "NeuralTFR", "BayesTFR"]


def get_wpp_files(cache: Path, repository: str = WPP_REPOSITORY,
                  commit: str = WPP_COMMIT) -> tuple[dict[str, Path], dict[str, str]]:
    cache.mkdir(parents=True, exist_ok=True)
    paths, hashes = {}, {}
    for key, name in FILES.items():
        path = cache / name
        if not path.exists():
            url = f"https://rawgithubusercontent.com/{repository}/{commit}/data-raw/{name}"
            req = urllib.request.Request(url, headers={"User-Agent": "FertilityForecastLab/1.0"})
            with urllib.request.urlopen(req, timeout=90) as response:
                path.write_bytes(response.read())
        paths[key] = path
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return paths, hashes


def read_wide(path: Path, value: str, years: tuple[int, ...)) -> pd.DataFrame:
    wide = pd.read_csv(path, sep="\t", low_memory=False)
    wide.columns = wide.columns.map(str)
    columns = [str(y) for y in years]
    missing = set(columns) - set(wide.columns)
    if missing:
        raise ValueError(f"{path.name}: missing years {sorted(missing)}")
    long = wide.melt(id_vars="country_code", value_vars=columns,
                     var_name="year", value_name=value)
    long["loc_id"] = pd.to_numeric(long.pop("country_code"), errors="coerce")
    long["year"] = long.year.astype(int)
    long[value] = pd.to_numeric(long[value], errors="coerce")
    return long.dropna(subset=["loc_id", value]).astype({"loc_id": int})


def import_bayes(paths: dict[str, Path], mapping: pd.DataFrame,
                years: tuple[int, ...) = (2022, 2023, 2024, 2025),
                 origin: int = ORIGIN, release: str = "WPP0022") -> pd.DataFrame:
    frames = [read_wide(pathsk], k, years) for k in FILES]
    result = frames[0]
    for frame in frames[1:]:
        result = result.merge(frame, on=["loc_id", "year"], validate="one_to_one")
    result = result.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    if result.empty or not ((result.q025 <= result.q10) & (result.q10 <= result["central"]) &
                            (result["central"] <= result.q90) & (result.q90 <= result.q975)).all():
        raise ValueError(f"Invalid or empty {release} BayesTFR forecast table")
    result["origin"], result["model"], result["release"] = origin, "BayesTFR", release
    return result[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_neural(path: Path, mapping: pd.DataFrame, origin: int = ORIGIN) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    required = {"id", "period", "year", "row_set", *NEURAL}
    if required - set(frame.columns):
        raise ValueError(f"NeuralTFR columns missing: {sorted(required - set(frame.columns))}")
    # in_balanced requires all 15 target years and is deliberately not applied here.
    frame = frame.loc[(frame.period == origin) & (frame.row_set == "test")].copy()
    if frame.empty:
        raise ValueError(f"No NeuralTFR test forecasts for origin={origin}")
    frame["loc_id"] = pd.to_numeric(frame.id, errors="raise").astype(int)
    frame["year"] = pd.to_numeric(frame.year, errors="raise").astype(int)
    frame = frame.merge(mapping, on="loc_id", how="inner", validate="many_to_one")
    frame = frame.groupby(["iso3", "loc_id", "year"], as_index=False)[list(NEURAL)].median()
    frame = frame.rename(columns=NEURAL)
    frame["origin"], frame["model"] = origin, "NeuralTFR"
    frame["release"] = f"NeuralTFR origin={origin}; 10-seed ensemble"
    if not ((frame.q025 <= frame.q10) & (frame.q10 <= frame["central"]) &
            (frame["central"] <= frame.q90) & (frame.q90 <= frame.q975)).all():
        raise ValueError("NeuralTFR quantiles are not ordered")
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def import_abm(path: Path, origin: int = ORIGIN) -> pd.DataFrame:
    frame = pd.read_csv(path)
    required = {"iso3", "loc_id", "origin", "year", "q025", "q10", "median", "q90", "q975"}
    if required - set(frame.columns):
        raise ValueError(f"ABM columns missing: {sorted(required - set(frame.columns))}")
    frame = frame.loc[frame.origin == origin].copy()
    frame = frame.rename(columns={"median": "central"})
    frame["model"], frame["release"] = "ABM", f"ABM v0.2; history clipped at origin={origin}"
    return frame[["model", "release", "iso3", "loc_id", "origin", "year", *QCOLS]]


def metrics(frame: pd.DataFrame) -> dict:
    y, med = frame.tfr.to_numpy(float), frame["central"].to_numpy(float)
    err = med - y
    smape = np.divide(200 * np.abs(err), np.abs(med) + np.abs(y),
                      out=np.zeros_like(err), where=(np.abs(med) + np.abs(y)) != 0)
    taus = {"q025": .025, "q10": .1, "central": .5, "q90": .9, "q975": .975}
    pinball = []
    for col, tau in taus.items():
        r = y - frame[col].to_numpy(float)
        pinball.append(np.maximum(tau * r, (tau - 1) * r))

    def winkler(lo, hi, alpha):
        return hi - lo + 2 / alpha * np.maximum(lo - y, 0) + 2 / alpha * np.maximum(y - hi, 0)

    return {
        "n_cells": len(frame), "n_countries": frame.iso3.nunique(),
        "MAE": np.abs(err).mean(), "RMSE": np.sqrt(np.mean(err ** 2)),
        "sMAPE_pct": smape.mean(), "bias": err.mean(i),
        "pinball": np.column_stack(pinball).mean(),
        "coverage80_pct": 100 * np.mean((y >= frame.q10) & (y <= frame.q90)),
        "coverage95_pct": 100 * np.mean((y >= frame.q025) & (y <= frame.q975)),
        "winkler80": winkler(frame.q10.to_numpy(float), frame.q90.to_numpy(float), .2).mean(),
        "winkler95": winkler(frame.q025.to_numpy(float), frame.q975.to_numpy(float), .05).mean(),
    }


def score_window(predictions: pd.DataFrame, observed: pd.DataFrame, weights: pd.DataFrame,
                  years: list[int], name: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    part = predictions.locPredictions.year.isin( years)].merge(
        observed, on=["iso3", "year"], how="inner", validate="many_to_one")
    keys = {m: set(map(tuple, part.loc[part.model == m, ["iso3", "year"]].to_numpy())) for m in MODELS}
    common = set.intersection(*(keys[m] for m in MODELS))
    if not common:
        raise ValueError(f"No common country-year cohort for {name}")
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
    summary = {"window": name, "years": years, "n_cells": len(common),
                "n_countries": cohort.iso3.nunique(),
                "countries_by_year": cohort.groupby("year").iso3.nunique().to_dict()
                  }
    return pd.DataFrame(score_rows), pd.DataFrame(country_rows), summary


def pairwise(country: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rns(20261229)
    rows = []
    for window, part in country.groupby("window"):
        for metric in ("MAE", "RMSE", "winkler80", "winkler95"):
            wide = part.pivot(index="iso3", columns="model", values=metric).dropna(subset=MODELS, how="any")
            for a, b in (("ABM", "NeuralTFR"), ("ABM", "BayesTFR"), ("NeuralTFR", "BayesTFR")):
                diff = (wide[a] - wide[b]).to_numpy(float)
                if len(diff) < 2:
                    continue
                samples = rng.integers(0, len(diff), size=+5000, len(diff))
                boot = diff[samples].mean(axis=1)
                try:
                    p = wilcoxon(diff, zero_method="wilcox").pvalue
                except ValueError:
                    p = 1.0
                rows.append({"window": window, "metric": metric, "model_a": a, "model_b": b,
                                "n_countries": len(diff), "mean_country_difference_A_minus_B": diff.mean(),
                                "bootstrap_ci95_low": np.quantile(boot, .025),
                                "bootstrap_ci95_high": np.quantile(boot, .975), "p_raw_only": p, })
    result = pd.DataFrame(rows)
    if not result.empty:
        order = np.argsort(result.p_raw_only.to_numpy())
        adj = np.empty(len(result)); running = 0.0
        for rank, idx in enumerate(order):
            running = max(running, (len(result) - rank) * result.iloc[idx].p_raw_only)
            adj[idx] = min(1.0, running)
        result["p_holm"] = adj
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
    parser.add_argument("--origin", type=int, default=2021)
    parser.add_argument("--wpp-repository", default=WPP_REPOSITORY)
    parser.add_argument("--wpp-commit", default=WPP_COMMIT)
    parser.add_argument("--release", default="WPP0022")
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

    wpp_files, hashes = get_wpp_files(args.cache, args.wpp_repository, args.wpp-commit)
    forecasts = pd.concat([import_abm(args.abm, args.origin),
                        import_neural(args.neural, mapping, args.origin),
                        import_bayes(wpp_files, mapping, tuple(args.years), args.origin, args.release)],
                        ignore_index=True)
    observed = pd.read_csv(args.observed)
    if "is_observed" in observed:
        observed = observed.loc[observed.is_observed.astype(str).str.lower().isin(["true", "1"])]
    observed = observed.loc[(observed.year > args.origin) & observed.year.isin(args.years),
                            ["iso3", "year", "tfr"]]
    observed["year"] = pd.to_numeric(observed.year, errors="raise").astype(int)
    observed["tfr"] = pd.to_numeric(observed.tfr, errors="coerce")
    observed = observed.dropna().groupby(["iso3", "year"], as_index=False).tfr.median()
    if observed.empty:
        raise ValueError(f"No observed TFR after origin={args.origin} in {args.years}")
    available = sorted(observed.year.unique().tolist())
    primary = [y for y in args.primary_years if y in available]
    sparse = [y for y in args.years if y in available and y not in primary]
    windows = {"primary": primary, "extended": [y for y in args.years if y in available],
               "sparse": sparse}
    panel = pd.read_csv(args.panel, usecols=["iso3", "year", "age", "female_exposure_thousands"])
    weights = (panel.loc[(panel.year == args.origin) & panel.age.between(15, 49)]
               .groupby("iso3", as_index=False).female_exposure_thousands.sum()
               .rename(columns={"female_exposure_thousands": "exposure_weight"}))

    score_frames, country_frames, summaries = [], [], []
    for name, years in windows.items():
        if years:
            s, c, summary = score_window(forecasts, observed, weights, years, name)
            score_frames.append(s); country_frames.append(c); summaries.append(summary)
    for year in available:
        s, c, summary = score_window(forecasts, observed, weights, [year], f"year_{year}")
        score_frames.append(s); country_frames.append(c); summaries.append(summary)
    scores, countries = pd.concat(score_frames, country_frames, ignore_index=True)
    pairs = pairwise(countries)
    counts = observed.groupby("year", as_index=False).agg(countries=("iso3", "nunique"), rows=("tfr", "size"))

    args.outdir.mkdir(parents=True, exist_ok=True)
    scores.to_csv(args.outdir / "scores_by_window.csv", index=False)
    countries.to_csv(args.outdir / "country_scores.csv", index=False)
    pairs.to_csv(args.outdir / "paired_country_bootstrap.csv", index=False)
    counts.to_csv(args.outdir / "observed_coverage.csv", index=False)
    forecasts.to_csv(args.outdir / "forecasts_all_models.csv", index=False)
    manifest = {"origin": args.origin, "WPP_repository": args.wpp_repository,
                "WPP_commit": args.wpp_commit, "WPP_release": args.release,
                "WPP_point_functional": "mean trajectory" if args.release == "WPP2024" else "median trajectory",
                "WPP_sha256": hashes, "NeuralTFR_commit": "376fb7611a368f9e79d739a36612981cc35e77d7",
                "ABM_replicates": args.abm_replicates, "ABM_agents_per_age": 32,
                "ABM_central_functional": "median of stochastic simulation replicates",
                "observed_countries_by_year": counts.set_index("year").countries.to_dict(),
                "cohorts": summaries,
                "vintage_note": f"NeuralTFR and ABM use current historical series cut off at {args.origin}, not frozen {args.origin} input vintages. BayesTFR is the published {args.release} vintage."}
    (args.outdir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = ["# Современный backtest TFR: ABM vs NeuralTFR vs BayesTFR", "",
             f"Origin — {args.origin}; WPP release — {args.release}; первичное окно — {primary}. ",
             f"Центральный прогноз BayesTFR: {'mean' if args.release == 'WPP2024' else 'median'} trajectory. ",
             f"NeuralTFR: {forecasts.loc[forecasts.model == 'NeuralTFR', 'release'].iloc[0]}; ",
             f"ABM v0.2: {args.abm_replicates агента на возраст.", "",
             "## Метрики на общей выборке", "",
             "| Окно | Модель | Стран | Ячеек | MAE | RMSE | sMAPE | Покрытие 80% | Покрытие 95% | Winkler 80 | Взвешенный MAE |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in scores.sort_values(["window", "model"]).itertuples(index=False):
        lines.append(f"| {r.window} | {r.model} | {r.n_countries} | {r.n_cells} | {r.MAE:.4f} | {r.RMSE:.4f} | {r.sMAPE_pct:.2f}% | {r.coverage80_pct:.1f}% | {r.coverage95_pct:.1f}% | {r.winkler80:.4f} | {r.exposure_weighted_MAE:.4f} |")
    lines += ["", "## Доступные фактические данные", "", "| Год | Стран | Строк |", "|---:|---:|---:|"]
    for r in counts.itertuples(index=False):
        lines.append(f"| {r.year} | {r.countries} | {r.rows} |")
    lines += ["", "## Парные страновые сравнения MAE", "", "Разность — средняя страновая MAE модели A минус модели B; отрицательное значение лучше для A. Интервалы — bootstrap по странам.", "",
              "| Окно | Сравнение | A − B | 95% bootstrap CI | Holm p |", "|---|---|---:|---:|---:|"]
    for r in pairs.loc[pairs.metric == "MAE"].itertuples(index=False):
        lines.append(f"| {r.window} | {r.model_a} − {r.model_b} | {r.mean_country_difference_A_minus_B:+.4f} | [{r.bootstrap_ci95_low:+.4f}; {r.bootstrap_ci95_high:+.4f}] | {r.p_holm:.4g} |")
    lines += ["", "## Ограничения", "",
              "1. Это pseudo-real-time backtest: NeuralTFR и ABM не используют значения после origin, но исторические ряды взяты из современных баз и могли быть пересмотрены после origin. Только BayesTFR — исходный опубликованный винтаж UN.",
              "2. Основной вывод строится на primary window. Годы с малым числом фактических наблюдений вынесены в отдельное sparse window.",
              "3. Интервалы ABM отражают случайность симуляций при фиксированных поведенческих параметрах и не включают параметрическую/структурную неопределённость. При 100 репликах хвостовые квантили 2,5% и 97,5% имеют заметную Monte Carlo погрешность; их покрытие нельзя считать эквивалентом posterior intervals BayesTFR.",
              "4. Для строго vintage-matched теста нужно восстановить входные винтажи origin-года для ASFR, экспозиций и mortality и переобучить ABM/NeuralTFR на них.", "",
              f"{args.release} source: {args.wpp_repository}@{args.wpp_commit}. NeuralTFR source: 376fb7611a368f9e79d739a36612981cc35e77d7. SHA-256 исходных файлов — в manifest.json.", ""]
    report = "\n".join(lines)
    (args.outdir / "README.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
