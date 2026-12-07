import numpy as np
import pandas as pd

from evidently.legacy.metrics import MAPKMetric
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.pipeline.column_mapping import RecomType
from evidently.legacy.report import Report


def test_map_value():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MAPKMetric(k=2)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.5)
    assert np.isclose(results.current[1], 0.5)
    assert np.isclose(results.current[2], 0.6666666)


def test_map_value_judged_only():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MAPKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.3333333)
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.4444444)


def test_map_value_judged_only_scores():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1.25, 1.0, 0.3, 0.9, 0.8, 0.7, 1.0, 0.5, 0.3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = MAPKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping()
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.3333333)
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.4444444)


def test_map_counts_relevance_at_each_rank_once():
    # User a has a single relevant item. User b's only hit is at rank two;
    # ranks are supplied explicitly, in reverse order in the input.
    frame = pd.DataFrame(
        {"user_id": ["a", "b", "b"], "prediction": [1, 2, 1], "target": [1, 1, 0]}
    )
    metric = MAPKMetric(k=2)
    report = Report(metrics=[metric])
    report.run(
        reference_data=frame.iloc[::-1],
        current_data=frame,
        column_mapping=ColumnMapping(recommendations_type=RecomType.RANK),
    )

    result = metric.get_result()
    np.testing.assert_allclose(result.current, [0.5, 0.75])
    np.testing.assert_allclose(result.reference, [0.5, 0.75])
