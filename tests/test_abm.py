import numpy as np
import pandas as pd
import pytest

from fertility_lab.abm import (
    ABMConfig,
    _birth_probability_from_asfr,
    _group_birth_events,
    _initial_state_seed,
    _nested_process_seed,
    _person_year_exposure_fraction,
    _replicate_seed,
    calibrate_asfr_to_observed_tfr,
    forecast_countries,
    forecast_country,
    make_initial_agents,
    scale_asfr_to_observed_tfr,
    simulate_replicate,
)


def synthetic_inputs():
    years = np.arange(2000, 2024)
    rows = []
    for year in years:
        for age in range(15, 50):
            rate = 0.09 * np.exp(-0.005 * (year - 2000)) * np.exp(-((age - 28) / 11) ** 2 / 2)
            rows.append({"year": year, "age": age, "asfr_per_woman_year": rate})
    hist = pd.DataFrame(rows)
    pop = pd.DataFrame({
        "age": np.arange(101),
        "female_population_thousands": np.full(101, 2.4),
        "female_exposure_thousands": np.full(101, 2.0),
    })
    mortality = pd.DataFrame({"age": np.arange(101), "female_qx": np.full(101, 0.005)})
    return hist, pop, mortality


def test_replicate_seed_is_stable_and_separate_by_country_origin_and_replicate():
    first = _replicate_seed(1234, "RUS", 2006, 0)
    assert first == _replicate_seed(1234, "rus", 2006, 0)
    assert first != _replicate_seed(1234, "USA", 2006, 0)
    assert first != _replicate_seed(1234, "RUS", 2000, 0)
    assert first != _replicate_seed(1234, "RUS", 2006, 1)
    assert first != _replicate_seed(4321, "RUS", 2006, 0)
    initial = _initial_state_seed(1234, "RUS", 2006)
    assert initial == _initial_state_seed(1234, "rus", 2006)
    assert initial != first
    assert initial != _initial_state_seed(1234, "USA", 2006)


def test_nested_state_and_process_seeds_are_stable_and_separate():
    state_zero = _initial_state_seed(1234, "RUS", 2006)
    assert state_zero == _initial_state_seed(1234, "rus", 2006, 0)
    state_one = _initial_state_seed(1234, "RUS", 2006, 1)
    state_two = _initial_state_seed(1234, "RUS", 2006, 2)
    assert state_one == _initial_state_seed(1234, "RUS", 2006, 1)
    assert len({state_zero, state_one, state_two}) == 3

    process_zero = _nested_process_seed(1234, "RUS", 2006, 0, 3)
    assert process_zero == _replicate_seed(1234, "RUS", 2006, 3)
    process_other_state = _nested_process_seed(1234, "RUS", 2006, 1, 3)
    process_other_index = _nested_process_seed(1234, "RUS", 2006, 1, 4)
    assert process_other_state == _nested_process_seed(1234, "RUS", 2006, 1, 3)
    assert process_other_state != process_zero
    assert process_other_index != process_other_state


def test_initial_state_group_person_counts_match_population_stock_not_exposure():
    hist, pop, _ = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=8)
    agents = make_initial_agents(pop, hist, 2023, cfg, np.random.default_rng(42))
    assert np.sum(agents.weight) == pytest_approx(pop.female_population_thousands.sum() * 1000)
    assert abs(np.sum(agents.weight) - pop.female_exposure_thousands.sum() * 1000) > 1.0
    expected_people = round(pop.female_population_thousands.sum() * 1000)
    assert int(agents.agent_count.sum()) == expected_people
    assert np.all(agents.unit_weight.to_numpy() == 1.0)
    assert np.allclose(agents.weight, agents.agent_count)
    assert agents.age.min() == 0 and agents.age.max() == 100


def pytest_approx(value):
    import pytest
    return pytest.approx(value, rel=1e-10)


@pytest.mark.parametrize("bad_stock", [np.nan, -0.01])
def test_initial_agent_builder_rejects_missing_or_negative_population_stocks(bad_stock):
    hist, pop, _ = synthetic_inputs()
    pop.loc[20, "female_population_thousands"] = bad_stock
    with pytest.raises(ValueError, match="finite and non-negative"):
        make_initial_agents(pop, hist, 2023, ABMConfig(), np.random.default_rng(42))


def test_initial_agent_builder_rejects_duplicate_age_rows():
    hist, pop, _ = synthetic_inputs()
    duplicated = pd.concat([pop, pop.iloc[[20]]], ignore_index=True)
    with pytest.raises(ValueError, match="ages must be unique"):
        make_initial_agents(duplicated, hist, 2023, ABMConfig(), np.random.default_rng(42))


def test_initial_agent_count_is_population_not_prototype_count():
    hist, pop, _ = synthetic_inputs()
    low_resolution = make_initial_agents(
        pop, hist, 2023, ABMConfig(agents_per_age=8), np.random.default_rng(42)
    )
    high_resolution = make_initial_agents(
        pop, hist, 2023, ABMConfig(agents_per_age=64), np.random.default_rng(42)
    )

    expected_people = round(pop.female_population_thousands.sum() * 1000)
    assert int(low_resolution.agent_count.sum()) == expected_people
    assert int(high_resolution.agent_count.sum()) == expected_people
    assert (low_resolution.unit_weight == 1.0).all()
    assert (high_resolution.unit_weight == 1.0).all()


def test_birth_events_are_sampled_over_real_people_in_compressed_groups():
    rng = np.random.default_rng(20270101)
    person_counts = np.array([250_000], dtype=np.int64)
    probabilities = np.array([0.10], dtype=float)

    births = _group_birth_events(rng, person_counts, probabilities)

    assert births.shape == person_counts.shape
    assert 24_500 <= births[0] <= 25_500


def test_person_count_event_moments_do_not_depend_on_group_partition():
    total_people = 100_000
    probability = 0.08
    partitions = [
        np.full(8, total_people // 8, dtype=np.int64),
        np.full(64, total_people // 64, dtype=np.int64),
    ]
    expected_mean = total_people * probability
    expected_variance = total_people * probability * (1.0 - probability)

    for index, person_counts in enumerate(partitions):
        rng = np.random.default_rng(20270101 + index)
        draws = np.array([
            _group_birth_events(
                rng,
                person_counts,
                np.full(len(person_counts), probability),
            ).sum()
            for _ in range(1200)
        ])
        assert abs(draws.mean() - expected_mean) < 4.0 * np.sqrt(expected_variance / len(draws))
        assert draws.var(ddof=1) == pytest.approx(expected_variance, rel=0.10)


def test_asfr_birth_probability_and_person_year_denominator_use_midyear_mortality():
    qx = np.array([0.0, 0.10, 0.20])
    np.testing.assert_allclose(_person_year_exposure_fraction(qx), [1.0, 0.95, 0.90])
    assert _birth_probability_from_asfr(0.10, 0.10) == pytest_approx(0.095)


def test_simulation_returns_finite_nonnegative_tfr():
    hist, pop, mortality = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=8)
    result = simulate_replicate(hist, pop, mortality, 2023, 5, cfg, 7)
    assert list(result.year) == [2024, 2025, 2026, 2027, 2028]
    assert np.isfinite(result.tfr).all()
    assert (result.tfr >= 0).all()
    assert (result.female_exposure_15_49 > 0).all()
    assert result.female_exposure_15_49.iloc[0] == pytest_approx(84_000 * 0.9975)


def test_simulate_replicate_reuses_supplied_initial_population(monkeypatch):
    hist, pop, mortality = synthetic_inputs()
    initial_rng = np.random.default_rng(42)
    initial_agents = make_initial_agents(pop, hist, 2023, ABMConfig(agents_per_age=8), initial_rng)
    initial_snapshot = initial_agents.copy()

    def fail_if_reinitialized(*args, **kwargs):
        raise AssertionError("initial population should be supplied for this replicate")

    monkeypatch.setattr("fertility_lab.abm.make_initial_agents", fail_if_reinitialized)
    result = simulate_replicate(
        hist, pop, mortality, 2023, 2, ABMConfig(agents_per_age=8), 99,
        initial_agents=initial_agents,
    )

    assert len(result) == 2
    pd.testing.assert_frame_equal(initial_agents, initial_snapshot)


def test_forecast_country_initializes_latent_population_once_for_all_replicates(monkeypatch):
    import fertility_lab.abm as abm_module

    hist, pop, mortality = synthetic_inputs()
    initial_agents = pd.DataFrame({
        "age": [20],
        "parity": [0],
        "desired": [2],
        "education": [1],
        "income": [1],
        "housing": [1],
        "urban": [1],
        "behavior": [0],
        "agent_count": [100],
        "unit_weight": [1.0],
        "weight": [100.0],
    })
    make_calls = []
    replicate_initial_ids = []

    def make_once(*args, **kwargs):
        make_calls.append(1)
        return initial_agents.copy()

    def fake_simulate(*args, initial_agents=None, **kwargs):
        replicate_initial_ids.append(id(initial_agents))
        return pd.DataFrame({"year": [2024], "tfr": [1.5 + len(replicate_initial_ids) / 100]})

    monkeypatch.setattr(abm_module, "make_initial_agents", make_once)
    monkeypatch.setattr(abm_module, "simulate_replicate", fake_simulate)

    result = forecast_country(
        hist, pop, mortality, 2023, horizon=1, replicates=3,
        config=ABMConfig(agents_per_age=8), iso3="RUS",
    )

    assert len(make_calls) == 1
    assert len(set(replicate_initial_ids)) == 1
    assert result.loc[0, "replicates"] == 3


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


def test_wpp_age_schedule_is_rescaled_to_empirical_tfr_without_future_leakage():
    hist, _, _ = synthetic_inputs()
    hist = hist[hist.year <= 2020].copy()
    observed = pd.DataFrame({"year": [2018, 2019, 2021], "tfr": [1.8, 1.7, 0.1]})
    scaled = scale_asfr_to_observed_tfr(hist, observed, origin=2020)
    by_year = scaled.groupby("year")["asfr_per_woman_year"].sum()
    assert by_year.loc[2018] == pytest_approx(1.8)
    assert by_year.loc[2019] == pytest_approx(1.7)
    assert by_year.loc[2020] == pytest_approx(1.7)


def test_person_count_event_sampling_produces_between_replicate_uncertainty():
    hist, pop, mortality = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=8)
    result = forecast_country(hist, pop, mortality, 2023, 5, 20, cfg, iso3="RUS", loc_id=643)
    assert (result.q025 <= result.q10).all()
    assert (result.q10 <= result["median"]).all()
    assert (result["median"] <= result.q90).all()
    assert (result.q90 <= result.q975).all()
    assert (result.q975 - result.q025).max() > 0



def test_missing_empirical_tfr_keeps_original_wpp_asfr_schedule():
    hist, _, _ = synthetic_inputs()
    observed = pd.DataFrame(columns=["year", "tfr"])
    result, source = calibrate_asfr_to_observed_tfr(hist, observed, origin=2023)
    assert source == "wpp_asfr_fallback"
    pd.testing.assert_frame_equal(result.reset_index(drop=True), hist.reset_index(drop=True))



def test_parallel_country_forecasts_match_serial_results():
    hist, pop, mortality = synthetic_inputs()
    cfg = ABMConfig(agents_per_age=4, seed=1234)
    tasks = [
        (code, (hist, pop, mortality, 2023, 2, 2, cfg, code, loc_id, None))
        for code, loc_id in (("RUS", 643), ("USA", 840))
    ]

    serial = forecast_countries(tasks, workers=1)
    parallel = forecast_countries(tasks, workers=2)

    assert [code for code, _ in parallel] == [code for code, _ in serial]
    for (_, expected), (_, actual) in zip(serial, parallel):
        pd.testing.assert_frame_equal(actual, expected)


def test_parallel_country_forecasts_reject_zero_workers():
    import pytest
    with pytest.raises(ValueError, match="workers must be at least 1"):
        forecast_countries([], workers=0)


def synthetic_hfd_parity_distribution():
    rows = []
    for age in range(15, 50):
        for parity, share, population, top_coded in [
            (0, 0.20, 480.0, False),
            (1, 0.30, 720.0, False),
            (6, 0.50, 1200.0, True),
        ]:
            rows.append({
                "iso3": "AUT",
                "area_code": "1",
                "source_year": 2020,
                "reference_date": "2020-01-01",
                "age": age,
                "parity": parity,
                "share": share,
                "population": population,
                "top_coded": top_coded,
                "source_file": "AUTparity.txt",
                "source_file_sha256": "a" * 64,
                "archive_sha256": "b" * 64,
                "top_code_policy": "open-ended parity bucket collapsed to max_parity",
            })
    return pd.DataFrame(rows)


def test_hfd_parity_initialization_preserves_exact_age_parity_population_counts():
    hist, pop, _ = synthetic_inputs()
    parity = synthetic_hfd_parity_distribution()
    agents = make_initial_agents(
        pop,
        hist,
        2023,
        ABMConfig(agents_per_age=16),
        np.random.default_rng(42),
        initial_parity_distribution=parity,
    )

    reproductive = agents.loc[agents.age.between(15, 49)]
    grouped = reproductive.groupby(["age", "parity"]).agent_count.sum().unstack(fill_value=0)
    assert set(grouped.columns) == {0, 1, 6}
    assert (grouped[0] == 480).all()
    assert (grouped[1] == 720).all()
    assert (grouped[6] == 1200).all()
    assert (grouped.sum(axis=1) == 2400).all()
    assert (agents.unit_weight == 1.0).all()
    assert agents.attrs["parity_initialization"]["source"] == "hfd_input_age_parity"
    assert agents.attrs["parity_initialization"]["source_years"] == [2020]
    assert agents.attrs["parity_initialization"]["area_codes"] == ["1"]


def test_hfd_parity_distribution_rejects_missing_ages_and_invalid_shares():
    hist, pop, _ = synthetic_inputs()
    parity = synthetic_hfd_parity_distribution()
    missing_age = parity.loc[parity.age.ne(25)]
    with pytest.raises(ValueError, match="cover every age 15–49"):
        make_initial_agents(
            pop, hist, 2023, ABMConfig(), np.random.default_rng(42),
            initial_parity_distribution=missing_age,
        )

    bad_shares = parity.copy()
    bad_shares.loc[(bad_shares.age == 25) & (bad_shares.parity == 0), "share"] = 0.5
    with pytest.raises(ValueError, match="shares for age 25 must sum to one"):
        make_initial_agents(
            pop, hist, 2023, ABMConfig(), np.random.default_rng(42),
            initial_parity_distribution=bad_shares,
        )


def test_default_poisson_parity_fallback_is_explicit_in_initialization_metadata():
    hist, pop, _ = synthetic_inputs()
    agents = make_initial_agents(
        pop, hist, 2023, ABMConfig(agents_per_age=8), np.random.default_rng(42)
    )

    metadata = agents.attrs["parity_initialization"]

    assert metadata["source"] == "poisson_cohort_approximation"
    assert metadata["fallback_ages"].startswith("all reproductive-age women")


def synthetic_hfd_parity_distribution():
    rows = []
    for age in range(15, 50):
        for parity, share, population, top_coded in [
            (0, 0.20, 480.0, False),
            (1, 0.30, 720.0, False),
            (6, 0.50, 1200.0, True),
        ]:
            rows.append({
                "iso3": "AUT",
                "area_code": "1",
                "source_year": 2020,
                "reference_date": "2020-01-01",
                "age": age,
                "parity": parity,
                "share": share,
                "population": population,
                "top_coded": top_coded,
                "source_file": "AUTparity.txt",
                "source_file_sha256": "a" * 64,
                "archive_sha256": "b" * 64,
                "top_code_policy": "open-ended parity bucket collapsed to max_parity",
            })
    return pd.DataFrame(rows)


def test_hfd_parity_initialization_preserves_exact_age_parity_population_counts():
    hist, pop, _ = synthetic_inputs()
    parity = synthetic_hfd_parity_distribution()
    agents = make_initial_agents(
        pop,
        hist,
        2023,
        ABMConfig(agents_per_age=16),
        np.random.default_rng(42),
        initial_parity_distribution=parity,
    )

    reproductive = agents.loc[agents.age.between(15, 49)]
    grouped = reproductive.groupby(["age", "parity"]).agent_count.sum().unstack(fill_value=0)
    assert set(grouped.columns) == {0, 1, 6}
    assert (grouped[0] == 480).all()
    assert (grouped[1] == 720).all()
    assert (grouped[6] == 1200).all()
    assert (grouped.sum(axis=1) == 2400).all()
    assert (agents.unit_weight == 1.0).all()
    assert agents.attrs["parity_initialization"]["source"] == "hfd_input_age_parity"
    assert agents.attrs["parity_initialization"]["source_years"] == [2020]
    assert agents.attrs["parity_initialization"]["area_codes"] == ["1"]


def test_hfd_parity_distribution_rejects_missing_ages_and_invalid_shares():
    hist, pop, _ = synthetic_inputs()
    parity = synthetic_hfd_parity_distribution()
    missing_age = parity.loc[parity.age.ne(25)]
    with pytest.raises(ValueError, match="cover every age 15–49"):
        make_initial_agents(
            pop, hist, 2023, ABMConfig(), np.random.default_rng(42),
            initial_parity_distribution=missing_age,
        )

    bad_shares = parity.copy()
    bad_shares.loc[(bad_shares.age == 25) & (bad_shares.parity == 0), "share"] = 0.5
    with pytest.raises(ValueError, match="shares for age 25 must sum to one"):
        make_initial_agents(
            pop, hist, 2023, ABMConfig(), np.random.default_rng(42),
            initial_parity_distribution=bad_shares,
        )


def test_default_poisson_parity_fallback_is_explicit_in_initialization_metadata():
    hist, pop, _ = synthetic_inputs()
    agents = make_initial_agents(
        pop, hist, 2023, ABMConfig(agents_per_age=8), np.random.default_rng(42)
    )

    metadata = agents.attrs["parity_initialization"]

    assert metadata["source"] == "poisson_cohort_approximation"
    assert metadata["fallback_ages"].startswith("ages 15–49 use the current Poisson")
