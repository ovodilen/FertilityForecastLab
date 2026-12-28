import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'summarize_global.py'


def load_module():
    spec = importlib.util.spec_from_file_location('summarize_global', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pooled_metrics_supports_common_global_cohort():
    module = load_module()
    frame = pd.DataFrame({
        'iso3': ['RUS', 'CHN'], 'tfr': [1.4, 1.1], 'median': [1.5, 1.0],
        'q10': [1.3, .9], 'q90': [1.7, 1.2], 'q025': [1.2, .8], 'q975': [1.8, 1.3],
    })
    result = module.pooled_metrics(frame)
    assert result['country_years'] == 2
    assert result['countries'] == 2
    assert result['MAE'] == pytest.approx(.1)
    assert result['RMSE'] == pytest.approx(.1)
    assert result['coverage_80'] == 1.0
    assert result['coverage_95'] == 1.0
