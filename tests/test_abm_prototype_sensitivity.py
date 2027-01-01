import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "run_abm_prototype_sensitivity.py"
spec = importlib.util.spec_from_file_location("abm_prototype_sensitivity", SCRIPT)
sensitivity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sensitivity)


def test_summarize_predictions_groups_by_resolution_and_keeps_quantile_order():
    rows = []
    for prototype_count, shift in [(8, 0.1), (16, 0.0)]:
        for replicate, value in enumerate([1.0, 1.2, 1.4, 1.6]):
            rows.append({
                "prototype_count": prototype_count,
                "iso3": "RUS",
                "origin": 2000,
                "replicate": replicate,
                "year": 2001,
                "tfr": value + shift,
            })

    result = sensitivity.summarize_predictions(pd.DataFrame(rows))

    assert len(result) == 2
    assert result.prototype_count.tolist() == [8, 16]
    assert (result.replicate_count == 4).all()
    assert (result.q025 <= result.q10).all()
    assert (result.q10 <= result["median"]).all()
    assert (result["median"] <= result.q90).all()
    assert (result.q90 <= result.q975).all()
    assert result.loc[result.prototype_count.eq(8), "median"].iloc[0] == pytest.approx(1.4)


def test_evaluate_prototypes_uses_exact_common_cells_and_reports_stability():
    predictions = []
    for prototype_count, shift in [(8, 0.1), (16, 0.0)]:
        for iso3, origin, year, median in [
            ("AAA", 2000, 2001, 1.5),
            ("AAA", 2000, 2002, 1.4),
            ("BBB", 2000, 2001, 2.0),
        ]:
            if prototype_count == 16 and iso3 == "BBB":
                continue
            central = median + shift
            predictions.append({
                "prototype_count": prototype_count,
                "iso3": iso3,
                "origin": origin,
                "year": year,
                "q025": central - 0.3,
                "q10": central - 0.15,
                "median": central,
                "q90": central + 0.15,
                "q975": central + 0.3,
            })
    observed = pd.DataFrame({
        "iso3": ["AAA", "AAA", "BBB"],
        "year": [2001, 2002, 2001],
        "tfr": [1.4, 1.5, 1.8],
    })

    scores, by_origin, by_country, stability, coverage = sensitivity.evaluate_prototypes(
        pd.DataFrame(predictions), observed
    )

    assert scores.prototype_count.tolist() == [8, 16]
    assert scores.n_cells.tolist() == [2, 2]
    assert coverage["common_cells"] == 2
    assert coverage["common_countries"] == ["AAA"]
    assert set(by_origin.prototype_count) == {8, 16}
    assert set(by_country.iso3) == {"AAA"}
    assert len(stability) == 2
    reference = stability.loc[stability.prototype_count.eq(16)].iloc[0]
    assert reference.mean_abs_median_difference == pytest.approx(0.0)


def test_prototype_sensitivity_script_defines_config_loader_once():
    source = SCRIPT.read_text(encoding="utf-8")
    assert source.count("def load_config(") == 1
