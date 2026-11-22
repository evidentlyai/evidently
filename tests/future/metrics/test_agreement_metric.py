import numpy as np
import pandas as pd
import pytest

from evidently.core.datasets import Dataset
from evidently.core.metric_types import CountValue
from evidently.core.metric_types import SingleValue
from evidently.core.report import Report
from evidently.metrics import AgreementRate
from evidently.metrics import CohensKappa
from evidently.metrics import DisagreementCount
from evidently.metrics.agreement import judge_agreement


def run_metric(data: pd.DataFrame, metric):
    dataset = Dataset.from_pandas(data)
    report = Report([metric])
    run = report.run(dataset, None)
    return run._context.get_metric_result(metric)


# (first labels, second labels, agreement rate, Cohen's kappa, disagreements)
CASES = [
    # perfect agreement
    ([1, 1, 0, 0], [1, 1, 0, 0], 1.0, 1.0, 0),
    # systematic disagreement: kappa = -1
    ([0, 0, 1, 1], [1, 1, 0, 0], 0.0, -1.0, 4),
    # mixed: observed 6/8, expected 1/2, kappa = 0.5
    ([1, 1, 1, 0, 0, 0, 1, 0], [1, 1, 0, 0, 0, 1, 1, 0], 0.75, 0.5, 2),
    # chance-level agreement: kappa = 0
    ([0, 0, 1, 1], [0, 1, 0, 1], 0.5, 0.0, 2),
    # three labels: observed 3/4, expected 7/16, kappa = 5/9
    (["x", "y", "z", "x"], ["x", "y", "x", "x"], 0.75, 5 / 9, 1),
    # both raters constant on the same label: kappa defined as 1.0
    ([1, 1, 1], [1, 1, 1], 1.0, 1.0, 0),
]


@pytest.mark.parametrize("first,second,rate,kappa,disagreements", CASES)
def test_agreement_rate(first, second, rate, kappa, disagreements):
    data = pd.DataFrame({"judge_a": first, "judge_b": second})
    metric = AgreementRate(first_column="judge_a", second_column="judge_b")
    res = run_metric(data, metric)
    assert isinstance(res, SingleValue)
    assert res.value == pytest.approx(rate)


@pytest.mark.parametrize("first,second,rate,kappa,disagreements", CASES)
def test_cohens_kappa(first, second, rate, kappa, disagreements):
    data = pd.DataFrame({"judge_a": first, "judge_b": second})
    metric = CohensKappa(first_column="judge_a", second_column="judge_b")
    res = run_metric(data, metric)
    assert isinstance(res, SingleValue)
    assert res.value == pytest.approx(kappa)


@pytest.mark.parametrize("first,second,rate,kappa,disagreements", CASES)
def test_disagreement_count(first, second, rate, kappa, disagreements):
    data = pd.DataFrame({"judge_a": first, "judge_b": second})
    metric = DisagreementCount(first_column="judge_a", second_column="judge_b")
    res = run_metric(data, metric)
    assert isinstance(res, CountValue)
    assert res.count.value == disagreements
    assert res.share.value == pytest.approx(disagreements / len(first))


def test_cohens_kappa_with_reference():
    current = Dataset.from_pandas(pd.DataFrame({"judge_a": [1, 1, 0, 0], "judge_b": [1, 0, 0, 0]}))
    reference = Dataset.from_pandas(pd.DataFrame({"judge_a": [1, 0, 1, 0], "judge_b": [1, 0, 1, 0]}))
    metric = CohensKappa(first_column="judge_a", second_column="judge_b")
    run = Report([metric]).run(current, reference)
    res = run._context.get_metric_result(metric)
    assert isinstance(res, SingleValue)
    assert res.value == pytest.approx(0.5)


def test_judge_agreement_breakdown():
    stats = judge_agreement(
        pd.Series([1, 1, 1, 0, 0, 0, 1, 0]),
        pd.Series([1, 1, 0, 0, 0, 1, 1, 0]),
    )
    assert stats.count == 8
    assert stats.agreements == 6
    assert stats.disagreements == {(0, 1): 1, (1, 0): 1}


def test_judge_agreement_excludes_missing_pairs():
    stats = judge_agreement(
        pd.Series([1, None, 0, 1]),
        pd.Series([1, 1, None, 0]),
    )
    # only rows 0 and 3 have both labels present; they disagree on row 3
    assert stats.count == 2
    assert stats.agreement_rate == pytest.approx(0.5)


def test_judge_agreement_mismatched_lengths():
    with pytest.raises(ValueError, match="same length"):
        judge_agreement(pd.Series([1, 0]), pd.Series([1]))


def test_judge_agreement_empty():
    with pytest.raises(ValueError, match="no rows"):
        judge_agreement(pd.Series([], dtype=object), pd.Series([], dtype=object))


def test_judge_agreement_all_missing():
    with pytest.raises(ValueError, match="no rows"):
        judge_agreement(pd.Series([None, np.nan]), pd.Series([1, None]))
