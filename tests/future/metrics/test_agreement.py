import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import cohen_kappa_score

from evidently.core.datasets import Dataset
from evidently.core.metric_types import CountValue
from evidently.core.metric_types import SingleValue
from evidently.core.report import Report
from evidently.metrics import AgreementRate
from evidently.metrics import CohensKappa
from evidently.metrics import DisagreementCount


def run_metric(metric, frame, reference_frame=None):
    dataset = Dataset.from_pandas(frame)
    reference = None if reference_frame is None else Dataset.from_pandas(reference_frame)
    run = Report([metric]).run(dataset, reference)
    return run._context.get_metric_result(metric)


def test_agreement_rate():
    frame = pd.DataFrame({"rater_1": ["a", "b", "c", "c"], "rater_2": ["a", "a", "c", "b"]})
    result = run_metric(AgreementRate(first_column="rater_1", second_column="rater_2"), frame)
    assert isinstance(result, SingleValue)
    assert result.value == pytest.approx(0.5)


def test_agreement_rate_perfect_and_none():
    frame = pd.DataFrame({"rater_1": [1, 0, 1], "rater_2": [1, 0, 1]})
    result = run_metric(AgreementRate(first_column="rater_1", second_column="rater_2"), frame)
    assert result.value == pytest.approx(1.0)

    frame = pd.DataFrame({"rater_1": [1, 0], "rater_2": [0, 1]})
    result = run_metric(AgreementRate(first_column="rater_1", second_column="rater_2"), frame)
    assert result.value == pytest.approx(0.0)


def test_disagreement_count():
    frame = pd.DataFrame({"rater_1": ["a", "b", "c", "c"], "rater_2": ["a", "a", "c", "b"]})
    result = run_metric(DisagreementCount(first_column="rater_1", second_column="rater_2"), frame)
    assert isinstance(result, CountValue)
    assert result.count.value == 2
    assert result.share.value == pytest.approx(0.5)


def test_cohens_kappa_matches_sklearn():
    first = ["a", "b", "c", "c", "b", "a", "c", "b", "a", "c"]
    second = ["a", "a", "c", "b", "b", "a", "c", "c", "b", "c"]
    frame = pd.DataFrame({"rater_1": first, "rater_2": second})
    result = run_metric(CohensKappa(first_column="rater_1", second_column="rater_2"), frame)
    assert isinstance(result, SingleValue)
    assert result.value == pytest.approx(cohen_kappa_score(first, second))


def test_cohens_kappa_chance_and_negative():
    # Both raters split evenly and agree on half the rows: kappa is 0.
    frame = pd.DataFrame({"rater_1": [0, 0, 1, 1], "rater_2": [0, 1, 0, 1]})
    result = run_metric(CohensKappa(first_column="rater_1", second_column="rater_2"), frame)
    assert result.value == pytest.approx(0.0)

    frame = pd.DataFrame({"rater_1": ["a", "b"], "rater_2": ["b", "a"]})
    result = run_metric(CohensKappa(first_column="rater_1", second_column="rater_2"), frame)
    assert result.value == pytest.approx(-1.0)


def test_cohens_kappa_constant_columns():
    frame = pd.DataFrame({"rater_1": ["a", "a", "a"], "rater_2": ["a", "a", "a"]})
    result = run_metric(CohensKappa(first_column="rater_1", second_column="rater_2"), frame)
    assert result.value == pytest.approx(1.0)


def test_missing_values_are_excluded():
    frame = pd.DataFrame(
        {
            "rater_1": ["a", None, "b", "c", np.nan],
            "rater_2": ["a", "b", None, "a", "c"],
        }
    )
    # Only rows 0 and 3 have both labels, and they split agree/disagree.
    agreement = run_metric(AgreementRate(first_column="rater_1", second_column="rater_2"), frame)
    assert agreement.value == pytest.approx(0.5)

    disagreement = run_metric(DisagreementCount(first_column="rater_1", second_column="rater_2"), frame)
    assert disagreement.count.value == 1
    assert disagreement.share.value == pytest.approx(0.5)


def test_no_paired_rows_raises():
    frame = pd.DataFrame({"rater_1": ["a", None], "rater_2": [None, "b"]})
    with pytest.raises(ValueError, match="no rows where both columns have a value"):
        run_metric(AgreementRate(first_column="rater_1", second_column="rater_2"), frame)


def test_reference_data():
    current = pd.DataFrame({"rater_1": ["a", "b"], "rater_2": ["a", "a"]})
    reference = pd.DataFrame({"rater_1": ["a", "b"], "rater_2": ["a", "b"]})
    metric = AgreementRate(first_column="rater_1", second_column="rater_2")
    calculation = metric.to_calculation()
    current_result, reference_result = calculation.calculate(
        None, Dataset.from_pandas(current), Dataset.from_pandas(reference)
    )
    assert current_result.value == pytest.approx(0.5)
    assert reference_result.value == pytest.approx(1.0)


def test_all_three_metrics_in_one_report():
    frame = pd.DataFrame({"rater_1": ["a", "b", "c"], "rater_2": ["a", "c", "c"]})
    report = Report(
        [
            AgreementRate(first_column="rater_1", second_column="rater_2"),
            CohensKappa(first_column="rater_1", second_column="rater_2"),
            DisagreementCount(first_column="rater_1", second_column="rater_2"),
        ]
    )
    snapshot = report.run(Dataset.from_pandas(frame), None)
    values = [metric["value"] for metric in snapshot.dict()["metrics"]]
    assert values[0] == pytest.approx(2 / 3)
    assert values[2] == {"count": 1, "share": pytest.approx(1 / 3)}
