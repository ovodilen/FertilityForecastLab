from __future__ import annotations

import pandas as pd
import pytest

from fertility_lab.rfd import load_russia_rfd_asfr


def test_load_russia_rfd_asfr_clips_to_origin_and_returns_abm_schema(tmp_path):
    path = tmp_path / "rfd.csv"
    pd.DataFrame({
        "year": [2022, 2023, 2024],
        **{f"age_{age}": [0.01, 0.02, 0.03] for age in range(15, 50)},
    }).to_csv(path, index=False)

    result = load_russia_rfd_asfr(path, origin=2023)

    assert list(result.columns) == ["year", "age", "asfr_per_woman_year"]
    assert result.year.max() == 2023
    assert result.year.min() == 2022
    assert len(result) == 2 * 35
    assert set(result.age) == set(range(15, 50))
    assert result.loc[
        (result.year == 2023) & (result.age == 15), "asfr_per_woman_year"
    ].item() == pytest.approx(0.02)


def test_load_russia_rfd_asfr_requires_origin(tmp_path):
    path = tmp_path / "rfd.csv"
    pd.DataFrame({
        "year": [2022],
        **{f"age_{age}": [0.01] for age in range(15, 50)},
    }).to_csv(path, index=False)

    with pytest.raises(ValueError, match="origin 2023"):
        load_russia_rfd_asfr(path, origin=2023)
