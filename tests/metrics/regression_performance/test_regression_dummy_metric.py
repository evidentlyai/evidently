import pandas as pd
import pytest

from evidently.legacy.metrics import RegressionDummyMetric
from evidently.legacy.metrics.regression_performance.regression_dummy_metric import _optimal_mape_constant
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.report import Report


def test_optimal_mape_constant_symmetric_signed_targets() -> None:
    # Reciprocals of -1 and 1 sum to zero; the weighted median must not crash.
    assert _optimal_mape_constant(pd.Series([-1.0, 1.0])) in (-1.0, 1.0)


def test_optimal_mape_constant_all_zero_targets() -> None:
    assert _optimal_mape_constant(pd.Series([0.0, 0.0])) == 0.0


def test_optimal_mape_constant_ignores_zero_targets() -> None:
    assert _optimal_mape_constant(pd.Series([0.0, 5.0, 5.0])) == 5.0


def test_optimal_mape_constant_positive_targets() -> None:
    assert _optimal_mape_constant(pd.Series([1.0, 2.0, 100.0])) == 1.0


def _run_dummy_metric(current_target, reference_target=None):
    metric = RegressionDummyMetric()
    report = Report(metrics=[metric])
    current = pd.DataFrame({"target": current_target, "prediction": [0.0] * len(current_target)})
    reference = None
    if reference_target is not None:
        reference = pd.DataFrame({"target": reference_target, "prediction": [0.0] * len(reference_target)})
    report.run(current_data=current, reference_data=reference, column_mapping=ColumnMapping())
    return metric.get_result()


def test_regression_dummy_metric_symmetric_signed_targets() -> None:
    result = _run_dummy_metric([-1.0, 1.0], reference_target=[-1.0, 1.0])
    assert result.mean_abs_perc_error_default == pytest.approx(100.0)
    assert result.mean_abs_perc_error_by_ref == pytest.approx(100.0)


def test_regression_dummy_metric_all_zero_targets() -> None:
    result = _run_dummy_metric([0.0, 0.0], reference_target=[0.0, 0.0])
    assert result.mean_abs_perc_error_default == pytest.approx(0.0)
    assert result.mean_abs_perc_error_by_ref == pytest.approx(0.0)
