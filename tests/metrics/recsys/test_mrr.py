import numpy as np
import pandas as pd
import pytest

from evidently.legacy.metrics import MRRKMetric
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.pipeline.column_mapping import RecomType
from evidently.legacy.report import Report


def test_mrr_value():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MRRKMetric(k=2)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[1], 0.5)
    assert np.isclose(results.current[2], 0.5)
    assert np.isclose(results.current[3], 0.66666666)


def test_mrr_value_judged_only():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MRRKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.3333333)
    assert np.isclose(results.current[3], 0.4444444)


def test_mrr_value_judged_only_scores():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1.25, 1.0, 0.3, 0.9, 0.8, 0.7, 1.0, 0.5, 0.3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MRRKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping()
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.3333333)
    assert np.isclose(results.current[3], 0.4444444)


@pytest.mark.parametrize(
    ("current_targets", "k", "expected_reference"),
    [
        ([0, 1], 2, [0.0, 0.0, 1 / 3]),
        ([0, 1, 0, 0], 2, [0.0, 0.0, 1 / 3]),
        ([0, 1, 0, 0], 4, [0.0, 0.0, 1 / 3, 1 / 3]),
    ],
    ids=["shorter-current", "longer-current", "requested-cutoff"],
)
def test_mrr_reference_uses_its_own_ranking_length(current_targets, k, expected_reference):
    current = pd.DataFrame(
        {
            "user_id": ["a"] * len(current_targets),
            "prediction": range(1, len(current_targets) + 1),
            "target": current_targets,
        }
    )
    reference = pd.DataFrame({"user_id": ["a"] * 3, "prediction": [1, 2, 3], "target": [0, 0, 1]})
    metric = MRRKMetric(k=k)
    report = Report(metrics=[metric])
    report.run(
        current_data=current,
        reference_data=reference,
        column_mapping=ColumnMapping(recommendations_type=RecomType.RANK),
    )

    result = metric.get_result()
    assert result.current.tolist() == pytest.approx([0.0] + [0.5] * (len(current) - 1))
    assert result.reference.tolist() == pytest.approx(expected_reference)
