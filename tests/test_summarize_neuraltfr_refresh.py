import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "summarize_neuraltfr_refresh.py"


def load_module():
    spec = importlib.util.spec_from_file_location("summarize_neuraltfr_refresh", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prediction_rows(origin: int, years: range, ids: tuple[int, ...], seed_values: tuple[float, ...]):
    rows = []
    for loc_id, offset in zip(ids, (0.0, 0.4), strict=True):
        for seed_offset in seed_values:
            for year in years:
                median = 1.2 + offset + seed_offset + 0.001 * (year - origin)
                rows.append({
                    "id": loc_id, "period": origin, "year": year, "row_set": "test",
                    "y_hat_025": median - 0.2, "y_hat_100": median - 0.1,
                    "y_hat_500": median, "y_hat_900": median + 0.1,
                    "y_hat_975": median + 0.2,
                })
    return pd.DataFrame(rows)


def test_refresh_summary_compares_neuraltfr_and_spline_on_same_origin(tmp_path):
    module = load_module()
    new_path = tmp_path / "new.parquet"
    old_path = tmp_path / "old.parquet"
    spline_path = tmp_path / "spline.parquet"
    wpp_path = tmp_path / "wpp.csv"
    outdir = tmp_path / "reports"
    outdir.mkdir()

    prediction_rows(2025, range(2026, 2041), (643, 840), (0.0, 0.02)).to_parquet(
        new_path, index=False
    )
    prediction_rows(2023, range(2024, 2039), (643, 840), (0.0,)).to_parquet(
        old_path, index=False
    )
    prediction_rows(2025, range(2026, 2041), (643, 840), (-0.05,)).to_parquet(
        spline_path, index=False
    )
    pd.DataFrame({
        "loc_id": [643, 840],
        "iso3": ["RUS", "USA"],
        "country": ["Russia", "United States"],
    }).to_csv(wpp_path, index=False)

    manifest = module.summarize(new_path, old_path, wpp_path, outdir, spline_path)

    assert manifest["pooled_spline_2025"]["origin"] == 2025
    assert manifest["pooled_spline_2025"]["forecast_years"] == [2026, 2040]
    assert manifest["pooled_spline_2025"]["common_areas_with_neuraltfr"] == 2
    assert manifest["pooled_spline_2025"]["common_area_year_rows"] == 30

    comparison = pd.read_csv(outdir / "neural_vs_spline_2025.csv")
    assert len(comparison) == 30
    assert comparison.median_difference.mean() == pytest.approx(0.06, abs=1e-10)
    yearly = pd.read_csv(outdir / "neural_vs_spline_summary_by_year.csv")
    assert yearly.year.tolist() == list(range(2026, 2041))
    report = (outdir / "README.md").read_text(encoding="utf-8")
    assert "same-origin" in report
