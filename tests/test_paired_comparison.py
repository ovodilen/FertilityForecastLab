import pandas as pd

from scripts.compare_paired import compare_paired


def test_pairing_uses_identical_country_origin_year_cells_for_all_models():
    observed = pd.DataFrame({
        "iso3": ["RUS", "RUS", "CHN", "CHN"],
        "year": [2007, 2008, 2007, 2008],
        "tfr": [1.4, 1.4, 1.6, 1.6],
    })
    rows = []
    for model, bias in [("ABM", 0.2), ("NeuralTFR", 0.1), ("BayesTFR", 0.3)]:
        for country, year, value in [("RUS", 2007, 1.4), ("RUS", 2008, 1.4), ("CHN", 2007, 1.6), ("CHN", 2008, 1.6)]:
            if model == "BayesTFR" and country == "CHN" and year == 2008:
                continue
            rows.append({"model": model, "iso3": country, "origin": 2006, "year": year,
                         "median": value + bias, "q10": value + bias - .1,
                         "q90": value + bias + .1, "q025": value + bias - .2,
                         "q975": value + bias + .2})
    result = compare_paired(observed, pd.DataFrame(rows), resamples=100)
    assert not result.empty
    assert set(result.n_common_country_origin_years) == {3}
    assert set(result.n_countries) == {2}
    assert result.p_holm.between(0, 1).all()
