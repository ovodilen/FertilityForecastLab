import numpy as np
import pandas as pd
import pytest

from fertility_lab.forecast_stack import (
    BASE_MODELS,
    STACK_MODEL,
    blend_forecasts,
    fit_horizon_weights,
    historical_country_bootstrap,
    historical_country_holdout_validation,
    historical_forecast_wide,
)


def _historical_fixture():
    rows = []
    observed = []
    for country in range(40):
        iso3 = f"C{country:02d}"
        base = 1.2 + country * 0.02
        for origin in (1995, 2000):
            for horizon in range(1, 16):
                year = origin + horizon
                actual = base - 0.015 * (year - 1995)
                observed.append({
                    "iso3": iso3, "year": year, "tfr": actual, "is_observed": True
                })
                values = {
                    "NeuralTFR": actual + 0.10,
                    "PooledSplineQR": actual + 0.05,
                    "ABM-reconstruction": actual - 0.02,
                }
                for model, median in values.items():
                    rows.append({
                        "model": model,
                        "iso3": iso3,
                        "loc_id": country + 1,
                        "origin": origin,
                        "year": year,
                        "q025": median - 0.30,
                        "q10": median - 0.15,
                        "median": median,
                        "q90": median + 0.15,
                        "q975": median + 0.30,
                    })
    return pd.DataFrame(rows), pd.DataFrame(observed)


def _current_fixture(origin=2006):
    rows = []
    for country in range(40):
        iso3 = f"C{country:02d}"
        for horizon in range(1, 16):
            year = origin + horizon
            central = 1.3 + country * 0.02 - 0.01 * horizon
            for model, offset in [
                ("NeuralTFR", 0.10),
                ("PooledSplineQR", 0.05),
                ("ABM", -0.02),
            ]:
                median = central + offset
                rows.append({
                    "model": model,
                    "iso3": iso3,
                    "loc_id": country + 1,
                    "origin": origin,
                    "year": year,
                    "q025": median - 0.3,
                    "q10": median - 0.15,
                    "central": median,
                    "q90": median + 0.15,
                    "q975": median + 0.3,
                })
    return pd.DataFrame(rows)


def test_historical_wide_and_weights_exclude_future_outcomes():
    forecasts, observed = _historical_fixture()
    wide = historical_forecast_wide(forecasts, observed)
    manifest = fit_horizon_weights(wide, 2006)

    assert manifest["training_target_year_strictly_before_origin"] is True
    assert manifest["training_target_year_max"] == 2005
    assert manifest["forecast_origin"] == 2006
    assert manifest["training_rows"] > 100
    for band in manifest["horizon_bands"].values():
        weights = np.array([band["weights"][model] for model in BASE_MODELS])
        assert np.all(weights >= 0)
        assert weights.sum() == pytest.approx(1.0)
    assert manifest["horizon_bands"]["11-15"]["fallback_to_global"] is True


def test_blend_renormalizes_available_components_and_preserves_quantiles():
    forecasts, observed = _historical_fixture()
    manifest = fit_horizon_weights(historical_forecast_wide(forecasts, observed), 2006)
    current = _current_fixture()
    current = current.loc[~((current.iso3 == "C00") & (current.model == "ABM"))]

    stack, coverage = blend_forecasts(current, manifest)

    assert stack.model.unique().tolist() == [STACK_MODEL]
    assert len(stack) == 40 * 15
    assert coverage["stack_countries"] == 40
    fallback = stack.loc[stack.iso3.eq("C00")]
    assert fallback.component_count.eq(2).all()
    assert fallback.components_used.str.contains("NeuralTFR").all()
    values = stack[["q025", "q10", "central", "q90", "q975"]].to_numpy()
    assert np.all(values[:, 1:] >= values[:, :-1])
    assert np.all(values >= 0)


def test_blend_rejects_mismatched_origin_and_duplicate_rows():
    forecasts, observed = _historical_fixture()
    manifest = fit_horizon_weights(historical_forecast_wide(forecasts, observed), 2006)
    current = _current_fixture()
    current.loc[current.index[0], "origin"] = 2007
    with pytest.raises(ValueError, match="share the configured origin"):
        blend_forecasts(current, manifest)

    current = _current_fixture()
    current = pd.concat([current, current.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate current base-model"):
        blend_forecasts(current, manifest)


def test_historical_wide_rejects_duplicate_rows_and_filters_projections():
    forecasts, observed = _historical_fixture()
    duplicated = pd.concat([forecasts, forecasts.iloc[[0]]], ignore_index=True)
    with pytest.raises(ValueError, match="duplicate historical"):
        historical_forecast_wide(duplicated, observed)

    observed.loc[observed.index[0], "is_observed"] = False
    wide = historical_forecast_wide(forecasts, observed)
    assert not (wide.iso3.eq("C00") & wide.year.eq(1996)).any()


def test_stack_bootstrap_is_country_clustered_and_reproducible():
    forecasts, observed = _historical_fixture()
    first = historical_country_bootstrap(
        forecasts, observed, origins=(2000,), replicates=500, seed=7
    )
    second = historical_country_bootstrap(
        forecasts, observed, origins=(2000,), replicates=500, seed=7
    )
    pd.testing.assert_frame_equal(first, second)
    assert set(first.origin) == {2000}
    assert set(first.baseline_model) == set(BASE_MODELS)
    assert first.n_countries.gt(0).all()
    assert first.mae_ci95_low.le(first.mae_ci95_high).all()



def test_country_holdout_validation_excludes_heldout_countries_from_weight_fit():
    forecasts, observed = _historical_fixture()
    scores, comparisons, split = historical_country_holdout_validation(
        forecasts,
        observed,
        origins=(2000,),
        holdout_fraction=0.20,
        seed=7,
        bootstrap_replicates=200,
    )

    training = set(split["training_countries"])
    holdout = set(split["holdout_countries"])
    assert training.isdisjoint(holdout)
    assert len(training) == 32
    assert len(holdout) == 8
    assert set(scores.model) == {*BASE_MODELS, STACK_MODEL}
    assert set(scores.origin) == {2000}
    assert scores.n_countries.eq(8).all()
    assert set(comparisons.baseline_model) == set(BASE_MODELS)
    assert comparisons.n_countries.eq(8).all()
    assert comparisons.mae_ci95_low.le(comparisons.mae_ci95_high).all()
