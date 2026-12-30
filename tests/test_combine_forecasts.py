import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "combine_forecasts.py"


def write_forecast(path: Path, model: str, *, ihme: bool = False) -> None:
    pd.DataFrame([{
        "model": model,
        "iso3": "RUS",
        "loc_id": 643,
        "origin": 2023 if not ihme else 2021,
        "year": 2024,
        "q025": 1.0,
        "q10": None if ihme else 1.1,
        "median": 1.3,
        "q90": None if ihme else 1.5,
        "q975": 1.6,
    }]).to_csv(path, index=False)


def test_combine_forecasts_keeps_three_model_historical_backtest(tmp_path):
    abm = tmp_path / "abm.csv"
    neural = tmp_path / "neural.csv"
    bayes = tmp_path / "bayes.csv"
    out = tmp_path / "three_models.csv"
    write_forecast(abm, "ABM-reconstruction")
    write_forecast(neural, "NeuralTFR")
    write_forecast(bayes, "BayesTFR")

    subprocess.run([
        sys.executable, str(SCRIPT),
        "--abm", str(abm),
        "--neural", str(neural),
        "--bayes", str(bayes),
        "--out", str(out),
    ], check=True)

    result = pd.read_csv(out)
    assert set(result["model"]) == {"ABM-reconstruction", "NeuralTFR", "BayesTFR"}
    assert len(result) == 3


def test_combine_forecasts_adds_ihme_only_when_explicitly_requested(tmp_path):
    abm = tmp_path / "abm.csv"
    neural = tmp_path / "neural.csv"
    bayes = tmp_path / "bayes.csv"
    ihme = tmp_path / "ihme.csv"
    out = tmp_path / "four_models.csv"
    write_forecast(abm, "ABM-reconstruction")
    write_forecast(neural, "NeuralTFR")
    write_forecast(bayes, "BayesTFR")
    write_forecast(ihme, "IHME GBD 2021", ihme=True)

    subprocess.run([
        sys.executable, str(SCRIPT),
        "--abm", str(abm),
        "--neural", str(neural),
        "--bayes", str(bayes),
        "--ihme", str(ihme),
        "--out", str(out),
    ], check=True)

    result = pd.read_csv(out)
    assert set(result["model"]) == {"ABM-reconstruction", "NeuralTFR", "BayesTFR", "IHME GBD 2021"}
    gbd = result.loc[result["model"] == "IHME GBD 2021"].iloc[0]
    assert pd.isna(gbd["q10"])
    assert pd.isna(gbd["q90"])



def test_combine_forecasts_adds_pooled_spline_when_explicitly_requested(tmp_path):
    abm = tmp_path / "abm.csv"
    neural = tmp_path / "neural.csv"
    bayes = tmp_path / "bayes.csv"
    spline = tmp_path / "spline.csv"
    out = tmp_path / "four_models.csv"
    write_forecast(abm, "ABM-reconstruction")
    write_forecast(neural, "NeuralTFR")
    write_forecast(bayes, "BayesTFR")
    write_forecast(spline, "PooledSplineQR")

    subprocess.run([
        sys.executable, str(SCRIPT),
        "--abm", str(abm),
        "--neural", str(neural),
        "--bayes", str(bayes),
        "--spline", str(spline),
        "--out", str(out),
    ], check=True)

    result = pd.read_csv(out)
    assert set(result["model"]) == {
        "ABM-reconstruction", "NeuralTFR", "BayesTFR", "PooledSplineQR"
    }
    assert len(result) == 4
