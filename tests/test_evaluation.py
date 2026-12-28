import pandas as pd

from fertility_lab.evaluation import evaluate_forecasts


def test_common_evaluation_outputs_required_metrics():
    observed = pd.DataFrame({"iso3": ["RUS", "CHN"], "year": [2024, 2024], "tfr": [1.4, 1.1]})
    forecasts = pd.DataFrame({
        "model": ["ABM", "ABM"], "iso3": ["RUS", "CHN"], "origin": [2023, 2023],
        "year": [2024, 2024], "median": [1.5, 1.0], "q025": [1.2, 0.8],
        "q10": [1.3, 0.9], "q90": [1.7, 1.2], "q975": [1.8, 1.3],
    })
    score = evaluate_forecasts(observed, forecasts)
    assert score.iloc[0].n_countries == 2
    assert score.iloc[0].MAE > 0
    assert 0 <= score.iloc[0].coverage_80 <= 1


def test_evaluation_uses_annual_median_when_multiple_sources_report_same_year():
    observed = pd.DataFrame({
        "iso3": ["RUS", "RUS", "CHN"],
        "year": [2024, 2024, 2024],
        "tfr": [1.2, 1.6, 1.1],
    })
    forecasts = pd.DataFrame({
        "model": ["ABM", "ABM"], "iso3": ["RUS", "CHN"], "origin": [2023, 2023],
        "year": [2024, 2024], "median": [1.4, 1.1], "q025": [1.0, .8],
        "q10": [1.1, .9], "q90": [1.7, 1.2], "q975": [1.8, 1.3],
    })
    score = evaluate_forecasts(observed, forecasts)
    assert score.iloc[0].n_country_years == 2
    assert score.iloc[0].MAE == 0
