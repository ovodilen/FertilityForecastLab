import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "import_ihme_gbd.py"


def load_module():
    spec = importlib.util.spec_from_file_location("import_ihme_gbd", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_import_gbd_keeps_reference_forecasts_and_95_percent_interval(tmp_path):
    module = load_module()
    source = pd.DataFrame([
        {
            "location_id": 62, "location_name": "Russian Federation", "year_id": year,
            "measure_name": "Total Fertility Rate", "metric_id": 3, "metric_name": "Rate",
            "scenario_id": 0 if scenario == "Reference" else 1,
            "scenario_name": scenario, "val": value, "lower": value - .1, "upper": value + .1,
        }
        for year, value, scenario in [
            (2021, 1.50, "Reference"),
            (2022, 1.48, "Reference"),
            (2100, 1.20, "Reference"),
            (2022, 1.60, "High fertility"),
        ]
    ])
    gbd = tmp_path / "gbd.csv"
    source.to_csv(gbd, index=False)
    wpp = tmp_path / "wpp.csv"
    pd.DataFrame({
        "loc_id": [643], "iso3": ["RUS"], "country": ["Russian Federation"],
    }).to_csv(wpp, index=False)

    result = module.import_gbd(gbd, wpp, tmp_path / "forecasts.csv", min_mapped_locations=1)

    assert result[["origin", "year"]].values.tolist() == [[2021, 2022], [2021, 2100]]
    assert result.model.unique().tolist() == ["IHME GBD 2021"]
    assert result.iso3.unique().tolist() == ["RUS"]
    assert result.q025.tolist() == pytest.approx([1.38, 1.10])
    assert result.q975.tolist() == pytest.approx([1.58, 1.30])
    assert result["median"].tolist() == pytest.approx([1.48, 1.20])
    assert result[["q10", "q90"]].isna().all().all()


def test_import_gbd_uses_the_upstream_location_name_overrides(tmp_path):
    module = load_module()
    source = pd.DataFrame([{
        "location_id": 171, "location_name": "Democratic Republic of the Congo", "year_id": 2022,
        "measure_name": "Total Fertility Rate", "metric_id": 3, "metric_name": "Rate",
        "scenario_id": 0, "scenario_name": "Reference", "val": 5.0, "lower": 4.7, "upper": 5.3,
    }])
    gbd = tmp_path / "gbd.csv"
    source.to_csv(gbd, index=False)
    wpp = tmp_path / "wpp.csv"
    pd.DataFrame({
        "loc_id": [180], "iso3": ["COD"], "country": ["Democratic Republic of the Congo"],
    }).to_csv(wpp, index=False)

    result = module.import_gbd(gbd, wpp, tmp_path / "forecasts.csv", min_mapped_locations=1)

    assert result.iso3.tolist() == ["COD"]


def test_import_gbd_rejects_bad_uncertainty_bounds(tmp_path):
    module = load_module()
    source = pd.DataFrame([{
        "location_id": 62, "location_name": "Russian Federation", "year_id": 2022,
        "measure_name": "Total Fertility Rate", "metric_id": 3, "metric_name": "Rate",
        "scenario_id": 0, "scenario_name": "Reference", "val": 1.4, "lower": 1.5, "upper": 1.6,
    }])
    gbd = tmp_path / "gbd.csv"
    source.to_csv(gbd, index=False)
    wpp = tmp_path / "wpp.csv"
    pd.DataFrame({
        "loc_id": [643], "iso3": ["RUS"], "country": ["Russian Federation"],
    }).to_csv(wpp, index=False)

    with pytest.raises(ValueError, match="bounds"):
        module.import_gbd(gbd, wpp, tmp_path / "forecasts.csv", min_mapped_locations=1)


def test_import_gbd_maps_remaining_country_name_variants(tmp_path):
    module = load_module()
    locations = [
        (144, "Sri Lanka", "LKA", "Sri Lanka"),
        (275, "Palestine", "PSE", "State of Palestine"),
        (408, "Democratic People's Republic of Korea", "PRK",
         "Korea, Democratic People's Republic of"),
        (729, "Sudan", "SDN", "Sudan"),
        (834, "United Republic of Tanzania", "TZA", "Tanzania, United Republic of"),
    ]
    source = pd.DataFrame([{
        "location_id": loc_id, "location_name": gbd_name, "year_id": 2022,
        "measure_name": "Total Fertility Rate", "metric_id": 3, "metric_name": "Rate",
        "scenario_id": 0, "scenario_name": "Reference", "val": 2.0, "lower": 1.8, "upper": 2.2,
    } for loc_id, gbd_name, _, _ in locations])
    gbd = tmp_path / "gbd.csv"
    source.to_csv(gbd, index=False)
    wpp = tmp_path / "wpp.csv"
    pd.DataFrame([{
        "loc_id": loc_id, "iso3": iso3, "country": wpp_name,
    } for loc_id, _, iso3, wpp_name in locations]).to_csv(wpp, index=False)

    result = module.import_gbd(gbd, wpp, tmp_path / "forecasts.csv", min_mapped_locations=5)

    assert set(result.iso3) == {"LKA", "PSE", "PRK", "SDN", "TZA"}
    assert result.loc_id.nunique() == 5
