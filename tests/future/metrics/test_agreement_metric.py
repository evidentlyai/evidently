import json

import numpy as np
import pandas as pd
import pytest

from evidently.core.datasets import Dataset
from evidently.core.metric_types import CountValue
from evidently.core.metric_types import SingleValue
from evidently.core.report import Report
from evidently.core.report import _null_non_finite
from evidently.legacy.tests.base_test import TestStatus
from evidently.metrics import AgreementRate
from evidently.metrics import CohensKappa
from evidently.metrics import DisagreementCount
from evidently.metrics.agreement import judge_agreement
from evidently.tests import gte
from evidently.tests.numerical_tests import _comparison_description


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
    # chance level agreement: kappa = 0
    ([0, 0, 1, 1], [0, 1, 0, 1], 0.5, 0.0, 2),
    # three labels: observed 3/4, expected 7/16, kappa = 5/9
    (["x", "y", "z", "x"], ["x", "y", "x", "x"], 0.75, 5 / 9, 1),
    # both raters constant on the same label: kappa is undefined
    ([1, 1, 1], [1, 1, 1], 1.0, float("nan"), 0),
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
    if np.isnan(kappa):
        assert np.isnan(res.value)
    else:
        assert res.value == pytest.approx(kappa)


def test_cohens_kappa_constant_raters_do_not_clear_a_threshold():
    # Two judges that always say pass agree on every row, including
    # rows a reviewer marked fail, and that agreement carries no
    # discrimination. The observed agreement rate stays 1.0, while
    # kappa is undefined, so it cannot clear a kappa threshold the way
    # two judges that separate pass from fail and agree perfectly do.
    constant = judge_agreement(pd.Series(["pass"] * 4), pd.Series(["pass"] * 4))
    assert constant.agreement_rate == pytest.approx(1.0)
    assert np.isnan(constant.cohens_kappa)
    assert not constant.cohens_kappa >= 0.9
    discriminating = judge_agreement(
        pd.Series(["pass", "pass", "fail", "fail"]),
        pd.Series(["pass", "pass", "fail", "fail"]),
    )
    assert discriminating.cohens_kappa == pytest.approx(1.0)


def _run_kappa_report(first, second):
    data = Dataset.from_pandas(pd.DataFrame({"judge_a": first, "judge_b": second}))
    kappa = CohensKappa(first_column="judge_a", second_column="judge_b", tests=[gte(0.9)])
    rate = AgreementRate(first_column="judge_a", second_column="judge_b")
    return Report([kappa, rate]).run(data, None), kappa, rate


def _strict_loads(payload: str):
    def reject(constant):
        raise ValueError(f"non-strict JSON constant: {constant}")

    return json.loads(payload, parse_constant=reject)


def test_undefined_kappa_exports_as_null_in_strict_json():
    # The undefined kappa stays NaN in Python, but the report JSON
    # export must write null for it: a bare NaN token is not strict
    # JSON and strict parsers reject the whole report. Agreement is
    # still 100 percent for the always pass pair.
    run, kappa, rate = _run_kappa_report(["pass"] * 4, ["pass"] * 4)
    assert np.isnan(run._context.get_metric_result(kappa).value)
    assert run._context.get_metric_result(rate).value == pytest.approx(1.0)
    payload = run.json()
    assert "NaN" not in payload
    assert "Infinity" not in payload
    parsed = _strict_loads(payload)
    values = {metric["metric_name"].split("(")[0]: metric["value"] for metric in parsed["metrics"]}
    assert values["CohensKappa"] is None
    assert values["AgreementRate"] == pytest.approx(1.0)


def test_undefined_kappa_threshold_check_fails_and_says_undefined():
    # The kappa threshold check still fails for constant raters, and
    # its description says the value is undefined instead of
    # printing a comparison against NaN that never held.
    run, kappa, _ = _run_kappa_report(["pass"] * 4, ["pass"] * 4)
    (test_result,) = run._context.get_metric_result(kappa).tests
    assert test_result.status == TestStatus.FAIL
    assert "undefined" in test_result.description
    assert "nan" not in test_result.description.lower()
    parsed = _strict_loads(run.json())
    assert parsed["tests"][0]["status"] == TestStatus.FAIL.value
    assert "undefined" in parsed["tests"][0]["description"]


def test_discriminating_perfect_pair_kappa_one_passes_and_exports():
    # Two raters that separate pass from fail and agree on both
    # still get kappa 1.0, pass the same threshold check, and export
    # the numeric value.
    labels = ["pass", "pass", "fail", "fail"]
    run, kappa, rate = _run_kappa_report(labels, labels)
    assert run._context.get_metric_result(kappa).value == pytest.approx(1.0)
    assert run._context.get_metric_result(rate).value == pytest.approx(1.0)
    (test_result,) = run._context.get_metric_result(kappa).tests
    assert test_result.status == TestStatus.SUCCESS
    assert "Actual value 1.000 >= 0.900" in test_result.description
    parsed = _strict_loads(run.json())
    values = {metric["metric_name"].split("(")[0]: metric["value"] for metric in parsed["metrics"]}
    assert values["CohensKappa"] == pytest.approx(1.0)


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


def test_judge_agreement_breakdown_ignores_unused_categories():
    # A category dtype column can declare categories that no row uses
    # (a form the dataset parquet round trip preserves); unused
    # categories must not appear in the disagreement breakdown, not
    # even with a zero count, and agreeing pairs never belong there.
    cats = ["x", "y", "z", "w"]
    stats = judge_agreement(
        pd.Series(pd.Categorical(["x", "y", "x", "z", "y", "x"], categories=cats)),
        pd.Series(pd.Categorical(["x", "x", "x", "z", "y", "y"], categories=cats)),
    )
    assert stats.count == 6
    assert stats.agreements == 4
    assert stats.disagreements == {("x", "y"): 1, ("y", "x"): 1}


def test_judge_agreement_breakdown_unused_categories_perfect_agreement():
    cats = ["x", "y", "z", "w"]
    stats = judge_agreement(
        pd.Series(pd.Categorical(["x", "y", "x"], categories=cats)),
        pd.Series(pd.Categorical(["x", "y", "x"], categories=cats)),
    )
    assert stats.disagreements == {}


def test_judge_agreement_breakdown_keeps_category_used_by_one_rater():
    # A category one rater uses and the other does not is a real
    # disagreement and stays in the breakdown.
    cats = ["x", "y", "q", "w"]
    stats = judge_agreement(
        pd.Series(pd.Categorical(["x", "y", "x", "y"], categories=cats)),
        pd.Series(pd.Categorical(["x", "q", "q", "y"], categories=cats)),
    )
    assert stats.disagreements == {("x", "q"): 1, ("y", "q"): 1}


def test_judge_agreement_mixed_label_types_marginals():
    # Labels of different types on the two sides (integers against
    # their string spellings) are distinct labels. Chance agreement
    # must come from each label's own count; with no label shared,
    # expected agreement is zero and kappa equals the observed rate.
    stats = judge_agreement(pd.Series([1, 2, 1, 3]), pd.Series(["1", "1", "2", "3"]))
    assert stats.agreements == 0
    assert stats.expected_agreement == pytest.approx(0.0)
    assert stats.cohens_kappa == pytest.approx(0.0)


def test_judge_agreement_mixed_label_types_shared_labels():
    # When some labels are shared across the two sides, their own
    # counts drive the marginals: first {1: 2, 2: 2}, second
    # {1: 2, "2": 2}, so expected agreement is (2*2) / 16 = 0.25 and
    # kappa is 0 at the observed rate of 0.25.
    stats = judge_agreement(pd.Series([1, 1, 2, 2]), pd.Series([1, "2", 1, "2"]))
    assert stats.agreements == 1
    assert stats.expected_agreement == pytest.approx(0.25)
    assert stats.cohens_kappa == pytest.approx(0.0)


def test_null_non_finite_covers_numpy_scalars_and_arrays():
    # NumPy float32 and float16 NaNs are not Python floats, and an
    # array can carry non-finite entries inside a report value.
    # Both must export as null, not raise under allow_nan=False.
    cleaned = _null_non_finite(
        {
            "scalar": np.float32(np.nan),
            "array": np.array([1.0, np.inf, np.nan]),
            "pair": (np.float16(np.nan), 2.0),
        }
    )
    assert cleaned == {"scalar": None, "array": [1.0, None, None], "pair": (None, 2.0)}
    assert _strict_loads(json.dumps(cleaned, allow_nan=False))["array"] == [1.0, None, None]


def test_undefined_description_covers_numpy_float32_nan():
    # A metric value held as np.float32 NaN is still undefined, so
    # the description must not print a comparison against nan.
    description = _comparison_description(np.float32(np.nan), 0.9)
    assert "undefined" in description
    assert "nan" not in description.lower()


def test_undefined_description_covers_none_value():
    # A missing metric value reads as undefined too, rather than
    # raising while the description is being formatted.
    description = _comparison_description(None, 0.9)
    assert "undefined" in description
