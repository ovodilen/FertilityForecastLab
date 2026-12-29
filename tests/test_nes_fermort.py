from __future__ import annotations

import pandas as pd
import pytest

from fertility_lab.nes_fermort import import_nes_fertility, import_nes_mortality


def test_import_nes_fertility_scales_rates_and_preserves_open_age_groups(tmp_path):
    columns = ["Year", "Reg", "Group", *[f"Bra{age}" for age in range(15, 56)]]
    rows = []
    for year, value in ((2013, 2500.0), (2014, 3000.0)):
        rows.append([year, "1001", "T", *([value] * 41)])
    path = tmp_path / "BRa1989-2014.txt"
    pd.DataFrame(rows, columns=columns).to_csv(path, sep="\t", index=False)

    result = import_nes_fertility(path)

    youngest = result.loc[(result.age_code == 15) & (result.year == 2014)].iloc[0]
    oldest = result.loc[(result.age_code == 55) & (result.year == 2014)].iloc[0]
    assert youngest.age_group == "15_and_younger"
    assert oldest.age_group == "55_and_older"
    assert youngest.asfr_per_woman_year == pytest.approx(0.003)
    assert result.year.min() == 2013
    assert result.year.max() == 2014
    assert set(result.settlement_group) == {"T"}


def test_import_nes_mortality_keeps_sex_codes_and_converts_to_central_rates(tmp_path):
    columns = ["Year", "Reg", "Group", "Sex", *[f"Dra{age}" for age in range(101)]]
    path = tmp_path / "DRa1989-2014.txt"
    pd.DataFrame(
        [[2014, "1001", "T", "2", *([12000.0] * 101)],
         [2014, "1001", "T", "1", *([24000.0] * 101)]],
        columns=columns,
    ).to_csv(path, sep=" ", index=False)

    result = import_nes_mortality(path)

    infant = result.loc[(result.sex_code == "2") & (result.age_code == 0)].iloc[0]
    open_age = result.loc[(result.sex_code == "1") & (result.age_code == 100)].iloc[0]
    assert infant.central_death_rate_per_person_year == pytest.approx(0.012)
    assert open_age.age_group == "100_and_older"
    assert set(result.sex_code) == {"1", "2"}
    assert len(result) == 202


def test_import_nes_rejects_negative_rates(tmp_path):
    columns = ["Year", "Reg", "Group", *[f"Bra{age}" for age in range(15, 56)]]
    values = [1.0] * 41
    values[0] = -1.0
    path = tmp_path / "BRa.txt"
    pd.DataFrame([[2014, "1001", "T", *values]], columns=columns).to_csv(
        path, sep="\t", index=False
    )

    with pytest.raises(ValueError, match="negative rates"):
        import_nes_fertility(path)



def test_import_nes_fertility_supports_headerless_source_file(tmp_path):
    columns = ["Year", "Reg", "Group", *[f"Bra{age}" for age in range(15, 56)]]
    path = tmp_path / "BRa1989-2014.txt"
    path.write_text(
        "2014 1001 T " + " ".join(["3000"] * 41) + "\n",
        encoding="utf-8",
    )

    result = import_nes_fertility(path)

    assert len(result) == 41
    assert set(result.year) == {2014}
    assert set(result.region_code) == {"1001"}
    assert result.asfr_per_woman_year.eq(0.003).all()
