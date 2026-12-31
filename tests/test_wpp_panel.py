import pandas as pd

from fertility_lab.wpp import WPP_FILES, prepare_wpp_panel


def write(path, frame):
    frame.to_csv(path, index=False, compression="gzip" if path.suffix == ".gz" else None)


def test_prepare_wpp_panel_preserves_all_ages_and_scales_asfr(tmp_path):
    base = pd.DataFrame({
        "LocID": [643], "ISO3_code": ["RUS"], "Location": ["Russian Federation"],
        "Time": [2023], "AgeGrpStart": [15], "Variant": ["Medium"],
    })
    population = pd.concat([
        base.assign(AgeGrpStart=age, PopFemale=200.0 + age)
        for age in [0, 15, 49, 100]
    ], ignore_index=True)
    exposure = pd.concat([
        base.assign(AgeGrpStart=age, PopFemale=100.0 + age)
        for age in [0, 15, 49, 100]
    ], ignore_index=True)
    life = pd.concat([
        base.assign(AgeGrpStart=age, qx=0.01)
        for age in [0, 15, 49, 100]
    ], ignore_index=True)
    fertility = pd.concat([
        base.assign(AgeGrpStart=age, ASFR=100.0)
        for age in [15, 49]
    ], ignore_index=True)
    future_population = base.assign(Time=2024, AgeGrpStart=15, PopFemale=201.0)
    future = base.assign(Time=2024, AgeGrpStart=15, PopFemale=101.0)
    future_life = base.assign(Time=2024, AgeGrpStart=15, qx=0.01)

    write(tmp_path / WPP_FILES["fertility"], fertility)
    write(tmp_path / WPP_FILES["population_past"], population)
    write(tmp_path / WPP_FILES["population_future"], future_population)
    write(tmp_path / WPP_FILES["exposure_past"], exposure)
    write(tmp_path / WPP_FILES["exposure_future"], future)
    write(tmp_path / WPP_FILES["female_life_past"], life)
    write(tmp_path / WPP_FILES["female_life_future"], future_life)

    panel = prepare_wpp_panel(tmp_path, tmp_path / "panel.csv.gz")
    origin = panel[panel.year == 2023].set_index("age")
    assert set(origin.index) == {0, 15, 49, 100}
    assert origin.loc[15, "asfr_per_woman_year"] == 0.1
    assert pd.isna(origin.loc[0, "asfr_per_woman_year"])
    assert origin.loc[100, "female_qx"] == 0.01
    assert origin.loc[15, "female_population_thousands"] == 215.0
    assert origin.loc[15, "female_exposure_thousands"] == 115.0
    future_row = panel[(panel.year == 2024) & (panel.age == 15)].iloc[0]
    assert future_row.female_population_thousands == 201.0


def test_2026_togo_update_replaces_only_the_matching_exposure_key(tmp_path):
    base = pd.DataFrame({
        "LocID": [768], "ISO3_code": ["TGO"], "Location": ["Togo"],
        "Time": [2023], "AgeGrpStart": [15], "Variant": ["Medium"],
    })
    population = pd.concat([base.assign(AgeGrpStart=age, PopFemale=300.0 + age) for age in [0, 15]])
    exposure = pd.concat([base.assign(AgeGrpStart=age, PopFemale=100.0 + age) for age in [0, 15]])
    life = pd.concat([base.assign(AgeGrpStart=age, qx=0.01) for age in [0, 15]])
    fertility = base.assign(AgeGrpStart=15, ASFR=100.0)
    future_population = base.assign(Time=2024, AgeGrpStart=15, PopFemale=301.0)
    future = base.assign(Time=2024, AgeGrpStart=15, PopFemale=101.0)
    future_life = base.assign(Time=2024, AgeGrpStart=15, qx=0.01)
    write(tmp_path / WPP_FILES["fertility"], fertility)
    write(tmp_path / WPP_FILES["population_past"], population)
    write(tmp_path / WPP_FILES["population_future"], future_population)
    write(tmp_path / WPP_FILES["exposure_past"], exposure)
    write(tmp_path / WPP_FILES["exposure_future"], future)
    write(tmp_path / WPP_FILES["female_life_past"], life)
    write(tmp_path / WPP_FILES["female_life_future"], future_life)
    update_dir = tmp_path / "update-2026-01-19"
    update_dir.mkdir()
    update = base.assign(AgeGrpStart=15, PopFemale=777.0)
    update.to_csv(update_dir / "WPP2024_PopulationExposureBySingleAgeSex_Medium_Update.csv", index=False)
    panel = prepare_wpp_panel(tmp_path, tmp_path / "panel.csv.gz")
    row = panel[(panel.year == 2023) & (panel.age == 15)].iloc[0]
    assert row.female_exposure_thousands == 777.0
    assert row.female_population_thousands == 315.0
