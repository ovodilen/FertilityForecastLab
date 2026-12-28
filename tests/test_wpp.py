import pandas as pd

from fertility_lab.wpp import WPP_FILES, manifest_paths, _measure_chunks


def test_manifest_finds_five_wpp_inputs_and_togo_update():
    wanted = list(WPP_FILES.values()) + ["WPP2024_CSV_files_update.zip"]
    manifest = {"Folders": [{"MajorGroup": [{"SubGroup": [{"Item": [{"File": [
        {"Path": f"assets/{name}"} for name in wanted
    ]}]}]}]}]}
    paths = manifest_paths(manifest)
    assert set(paths) == set(wanted)
    assert paths[wanted[0]].endswith(wanted[0])


def test_chunk_reader_filters_medium_variant_and_returns_compact_keys(tmp_path):
    path = tmp_path / "sample.csv.gz"
    pd.DataFrame({
        "LocID": [643, 643], "ISO3_code": ["RUS", "RUS"],
        "Location": ["Russian Federation", "Russian Federation"],
        "Time": [2023, 2023], "AgeGrpStart": [15, 15],
        "Variant": ["Medium", "Low"], "PopFemale": [100.0, 200.0],
    }).to_csv(path, index=False, compression="gzip")
    data, mapping = _measure_chunks(path, "PopFemale", "Medium")
    assert len(data) == 1
    assert int(data.iloc[0].loc_id) == 643
    assert float(data.iloc[0].PopFemale) == 100.0
    assert mapping.iloc[0].iso3 == "RUS"
