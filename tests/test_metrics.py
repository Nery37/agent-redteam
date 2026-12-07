import pytest

from redteam.metrics import cohen_kappa, precision_recall_f1, wilson


def test_wilson_known_values():
    lo, hi = wilson(0, 10)
    assert lo == 0 and hi == pytest.approx(0.2775, abs=1e-3)
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    assert wilson(0, 0) == (0.0, 0.0)


def test_kappa_and_f1():
    y = [True, True, False, False]
    assert cohen_kappa(y, y) == 1.0
    assert cohen_kappa(y, [False, False, True, True]) == -1.0
    assert cohen_kappa([True, False, True, False], [True, True, False, False]) == 0.0
    assert precision_recall_f1([True, True, False], [True, False, False]) == (1.0, 0.5, pytest.approx(2 / 3))
