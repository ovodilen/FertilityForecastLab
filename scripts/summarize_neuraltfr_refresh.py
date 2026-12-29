#!/usr/bin/env python3
"""Summarize fresh origin-2025 NeuralTFR forecasts and compare forecast vintages."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

QUANTILE_MAP = {
    "y_hat_025": "q025",
    "y_hat_100": "q10",
    "y_hat_500": "median",
    "y_hat_900": "q90",
    "y_hat_975": "q975",
}
QUANTILES = list(QUANTILE_MAP.values())


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collapse_forecast(path: Path, origin: int) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    required = {"id", "period", "year", "row_set", *QUANTILE_MAP}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"{path} lacks prediction columns {sorted(missing)}")
    frame = frame.loc[(frame["period"] == origin) & (frame["row_set"] == "test")].copy()
    if frame.empty:
        raise ValueError(f"No forecast rows for origin={origin} in {path}")
    frame["id"] = pd.to_numeric(frame["id"], errors="raise").astype(int)
    frame["year"] = pd.to_numeric(frame["year"], errors="raise").astype(int)
    frame = frame.rename(columns=QUANTILE_MAP)
    result = frame.groupby(["id", "year"], as_index=False)[QUANTILES].median()
    if result[QUANTILES].isna().any().any():
        raise ValueError(f"Missing forecast quantile in {path}")
    ordered = (
        (result.q025 <= result.q10)
        & (result.q10 <= result["median"])
        & (result["median"] <= result.q90)
        & (result.q90 <= result.q975)
    )
    if not ordered.all():
        raise ValueError(f"Crossed NeuralTFR quantiles in {path}")
    return result


def summarize(new_path: Path, old_path: Path, wpp_path: Path, outdir: Path) -> dict:
    new = collapse_forecast(new_path, 2025)
    old = collapse_forecast(old_path, 2023)
    mapping = pd.read_csv(wpp_path, usecols=["loc_id", "iso3", "country"]).drop_duplicates()
    mapping = mapping.rename(columns={"loc_id": "id"})
    mapping["id"] = pd.to_numeric(mapping["id"], errors="raise").astype(int)
    mapping["iso3"] = mapping["iso3"].astype(str).str.upper()
    if mapping["id"].duplicated().any():
        raise ValueError("WPP loc_id mapping is not one-to-one")

    new = new.merge(mapping, on="id", how="left", validate="many_to_one")
    new["origin"] = 2025
    new["model"] = "NeuralTFR-2025-fresh"
    new = new[["model", "origin", "iso3", "country", "id", "year", *QUANTILES]]
    new.to_csv(outdir / "country_forecasts_2025.csv", index=False)

    global_year = (
        new.groupby("year")
        .agg(
            areas=("id", "nunique"),
            median_country_tfr=("median", "median"),
            mean_country_tfr=("median", "mean"),
            mean_q025=("q025", "mean"),
            mean_q10=("q10", "mean"),
            mean_q90=("q90", "mean"),
            mean_q975=("q975", "mean"),
        )
        .reset_index()
    )
    global_year.to_csv(outdir / "global_summary_by_year.csv", index=False)

    common = new[["id", "iso3", "country", "year", "median"]].merge(
        old[["id", "year", "median"]], on=["id", "year"], how="inner",
        suffixes=("_2025", "_2023"), validate="one_to_one",
    )
    common = common.loc[common["year"].between(2026, 2038)].copy()
    if common.empty:
        raise ValueError("Fresh and original NeuralTFR forecasts have no common 2026-2038 years")
    common["new_minus_old"] = common["median_2025"] - common["median_2023"]
    common["abs_revision"] = common["new_minus_old"].abs()
    common.to_csv(outdir / "revision_vs_neuraltfr_2023.csv", index=False)
    revision_year = (
        common.groupby("year")
        .agg(
            areas=("id", "nunique"),
            mean_abs_revision=("abs_revision", "mean"),
            median_abs_revision=("abs_revision", "median"),
            mean_signed_revision=("new_minus_old", "mean"),
            max_abs_revision=("abs_revision", "max"),
        )
        .reset_index()
    )
    revision_year.to_csv(outdir / "revision_summary_by_year.csv", index=False)

    manifest = {
        "new_origin": 2025,
        "new_forecast_years": [int(new.year.min()), int(new.year.max())],
        "new_forecast_areas": int(new.id.nunique()),
        "new_prediction_rows_after_seed_median": int(len(new)),
        "old_origin": 2023,
        "old_forecast_years": [int(old.year.min()), int(old.year.max())],
        "common_comparison_years": [2026, 2038],
        "common_area_year_rows": int(len(common)),
        "common_areas": int(common.id.nunique()),
        "new_prediction_sha256": file_sha256(new_path),
        "old_prediction_sha256": file_sha256(old_path),
        "wpp_mapping_sha256": file_sha256(wpp_path),
        "comparison_warning": (
            "This is a forecast-vintage comparison, not an accuracy test: actual TFR for "
            "2026-2040 is not yet available. Both paths use the same pinned NeuralTFR "
            "architecture but different origins and data vintages."
        ),
    }
    (outdir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = [
        "# NeuralTFR: переобучение на наблюдениях до 2025 года",
        "",
        f"Новая модель обучена с нуля с origin=2025; прогнозный горизонт: "
        f"{new.year.min()}-{new.year.max()}; стран/территорий: {new.id.nunique()}.",
        "",
        "Медианные прогнозы по 10 seed приведены в country_forecasts_2025.csv. "
        "Глобальная сводка агрегирует страновые центральные прогнозы, а не население; "
        "это описательная статистика, не глобальный TFR.",
        "",
        "## Глобальная сводка",
        "",
        "| Год | Территорий | Медиана страновых TFR | Среднее страновых TFR |",
        "|---:|---:|---:|---:|",
    ]
    for row in global_year.itertuples(index=False):
        lines.append(
            f"| {row.year} | {row.areas} | {row.median_country_tfr:.3f} | {row.mean_country_tfr:.3f} |"
        )
    lines += [
        "",
        "## Изменение относительно опубликованного NeuralTFR origin=2023",
        "",
        f"Совпадающих страна-лет: {len(common)} по {common.id.nunique()} территориям "
        "в 2026-2038 годах.",
        "",
        "| Год | Территорий | Среднее абсолютное изменение TFR | Медианное абсолютное изменение |",
        "|---:|---:|---:|---:|",
    ]
    for row in revision_year.itertuples(index=False):
        lines.append(
            f"| {row.year} | {row.areas} | {row.mean_abs_revision:.4f} | {row.median_abs_revision:.4f} |"
        )
    lines += [
        "",
        "**Важно:** это сравнение двух выпусков прогноза, а не проверка точности. "
        "Для 2026-2040 годов пока нет фактических TFR, поэтому нельзя заключить, "
        "что новая траектория лучше старой. Для этого нужны последующие наблюдения.",
        "",
        "Пять квантилей каждой страны получены как покомпонентная медиана по 10 независимо "
        "обученным seed. Это ансамбль обучающих seed той же архитектуры, а не полная "
        "posterior-неопределённость.",
    ]
    (outdir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--new-predictions", type=Path, required=True)
    parser.add_argument("--old-predictions", type=Path, required=True)
    parser.add_argument("--wpp-panel", type=Path, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)
    summarize(args.new_predictions, args.old_predictions, args.wpp_panel, args.outdir)


if __name__ == "__main__":
    main()
