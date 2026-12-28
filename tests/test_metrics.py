import numpy as np
import pytest

from fertility_lab.metrics import mae, rmse, smape, pinball_loss, interval_coverage, interval_score


def test_point_metrics():
    y = [1.0, 2.0, 0.0]
    p = [1.0, 1.0, 0.0]
    assert mae(y, p) == pytest.approx(1 / 3)
    assert rmse(y, p) == pytest.approx(np.sqrt(1 / 3))
    assert smape(y, p) == pytest.approx(200 / 9)


def test_pinball_and_interval_metrics():
    y = [1.0, 2.0, 3.0]
    assert pinball_loss(y, [1.0, 1.0, 1.0], 0.5) == pytest.approx(0.5)
    assert interval_coverage(y, [0.0, 1.5, 2.5], [1.5, 2.5, 3.5]) == pytest.approx(1.0)
    assert interval_score(y, [0.0, 1.5, 2.5], [1.5, 2.5, 3.5], 0.2) == pytest.approx(3.5 / 3)


def test_metrics_reject_bad_intervals():
    with pytest.raises(ValueError):
        interval_coverage([1], [2], [1])
