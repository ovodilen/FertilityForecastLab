import numpy as np
import pandas as pd

from fertility_lab.abm import ABMConfig, make_initial_agents, simulate_replicate, forecast_country


def synthetic_inputs():
    years = np.arange(2000, 2024)
    rows = []
    for year in years:
        for age in range(15, 50):
            rate = 0.09 * np.exp(-0.005 * (year - 2000)) * np.exp(-((age - 28) / 11) ** 2 / 2)
            rows.append({"year": year, "age": age, "asfr_per_woman_year": rate})
    hist = pd.DataFrame(rows)
    pop = pd.DataFrame({"age": np.arange(101), "female_exposure_thousands": np.full(101, 2.0)})
    mortality = pd.DataFrame({"age": np.arange(101), "female_qx": np.full(101, 0.005)})
    return hist, pop, mortality


def test_initial_agent_weights_match_population_exposure():
    hist, pop, _ = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=8)
    agents = make_initial_agents(pop, hist, 2023, cfg, np.random.default_rng(42))
    assert np.sum(agents.weight) == pytest_approx(pop.female_exposure_thousands.sum() * 1000)
    assert agents.age.min() == 0 and agents.age.max() == 100


def pytest_approx(value):
    import pytest
    return pytest.approx(value, rel=1e-10)


def test_simulation_returns_finite_nonnegative_tfr():
    hist, pop, mortality = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=8)
    result = simulate_replicate(hist, pop, mortality, 2023, 5, cfg, 7)
    assert list(result.year) == [2024, 2025, 2026, 2027, 2028]
    assert np.isfinite(result.tfr).all()
    assert (result.tfr >= 0).all()
    assert (result.female_exposure_15_49 > 0).all()


def test_ensemble_has_quantile_ordering_and_common_schema():
    hist, pop, mortality = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=6)
    result = forecast_country(hist, pop, mortality, 2023, 3, 3, cfg, iso3="RUS", loc_id=643)
    assert list(result.year) == [2024, 2025, 2026]
    assert (result.q025 <= result.q10).all()
    assert (result["q10"] <= result["median"]).all()
    assert (result["median"] <= result["q90"]).all()
    assert (result.q90 <= result.q975).all()
    assert set(result.model) == {"ABM-reconstruction"}
