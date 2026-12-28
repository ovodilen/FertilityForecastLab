import pandas as pd
import pytest

from fertility_lab.wpp import manifest_paths, _common


def test_manifest_finds_only_named_wpp_files():
    manifest = {"Folders": [{"Item": [{"File": [
        {"Path": "assets/one/WPP2024_Fertility_by_Age1.csv.gz"},
        {"Path": "assets/two/WPP2024_PopulationExposureBySingleAgeSex_Medium_1950-2023.csv.gz"},
        {"Path": "assets/two/WPP2024_PopulationExposureBySingleAgeSex_Medium_2024-2100.csv.gz"},
        {"Path": "assets/two/WPP2024_Life_Table_Complete_Medium_Female_1950-2023.csv.gz"},
        {"Path": "assets/two/WPP2024_Life_Table_Complete_Medium_Female_2024-2100.csv.gz"},
    ]}]}]}
    paths = manifest_paths(manifest)
    assert len(paths) == 5
    assert paths["WPP2024_Fertility_by_Age1.csv.gz"].endswith("WPP2024_Fertility_by_Age1.csv.gz")


def test_common_creates_age_year_and_country_keys():
    frame = pd.DataFrame({"LocID": [643], "Location": ["Russian Federation"],
                          "Time": [2023], "ISO3_code": ["RUS"], "AgeGrp": ["15"]})
    result = _common(frame)
    assert int(result.iloc[0].age) == 15
    assert int(result.iloc[0].year) == 2023
    assert result.iloc[0].iso3 == "RUS"
