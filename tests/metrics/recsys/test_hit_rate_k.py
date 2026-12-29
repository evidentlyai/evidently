import numpy as np
import pandas as pd

from evidently.legacy.metrics import HitRateKMetric
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.pipeline.column_mapping import RecomType
from evidently.legacy.report import Report


def test_hit_rate_value():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = HitRateKMetric(k=2)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.5)
    assert np.isclose(results.current[1], 0.5)
    assert np.isclose(results.current[2], 1)


def test_hit_rate_value_judged_only():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1, 2, 3, 1, 2, 3, 1, 2, 3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = HitRateKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.3333333)
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.6666666)


def test_hit_rate_value_judged_only_scores():
    current = pd.DataFrame(
        data=dict(
            user_id=["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            prediction=[1.25, 1.0, 0.3, 0.9, 0.8, 0.7, 1.0, 0.5, 0.3],
            target=[1, 0, 0, 0, 0, 0, 0, 0, 1],
        ),
    )

    metric = HitRateKMetric(k=3, no_feedback_users=True)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping()
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    results = metric.get_result()
    assert len(results.current) == 3
    assert np.isclose(results.current[0], 0.3333333)
    assert np.isclose(results.current[1], 0.3333333)
    assert np.isclose(results.current[2], 0.6666666)


def test_hit_rate_k_larger_than_max_rank(tmp_path):
    # Regression test for #1233: k larger than the number of recommendation
    # ranks in the data must not crash rendering or snapshot loading.
    current = pd.DataFrame(
        data={
            "user_id": ["a", "a", "a", "b", "b", "b", "c", "c", "c"],
            "prediction": [1, 2, 3, 1, 2, 3, 1, 2, 3],
            "target": [1, 0, 0, 0, 0, 0, 0, 0, 1],
        },
    )

    metric = HitRateKMetric(k=10)
    report = Report(metrics=[metric])
    column_mapping = ColumnMapping(recommendations_type=RecomType.RANK)
    report.run(reference_data=None, current_data=current, column_mapping=column_mapping)

    assert report._repr_html_()

    snapshot = tmp_path / "report.json"
    report.save(str(snapshot))
    loaded_report = Report.load(str(snapshot))
    assert loaded_report._repr_html_()
