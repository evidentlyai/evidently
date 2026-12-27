from collections import Counter
from typing import List
from typing import Optional
from typing import Tuple

import pandas as pd

from evidently.core.datasets import Dataset
from evidently.core.metric_types import BoundTest
from evidently.core.metric_types import CountCalculation
from evidently.core.metric_types import CountMetric
from evidently.core.metric_types import Metric
from evidently.core.metric_types import SingleValueCalculation
from evidently.core.metric_types import SingleValueMetric
from evidently.core.report import Context
from evidently.tests import Reference
from evidently.tests import eq


class PairedLabelMetric(Metric):
    """Base class for metrics that compare two label columns row by row.

    Rows where either column is missing are excluded from the calculation,
    so the metrics describe agreement on the rows both raters labelled.
    """

    first_column: str
    """Name of the first label column."""
    second_column: str
    """Name of the second label column."""


def _paired_labels(dataset: Dataset, first_column: str, second_column: str) -> List[Tuple[object, object]]:
    first = dataset.column(first_column).data
    second = dataset.column(second_column).data
    pairs = [
        (first_value, second_value)
        for first_value, second_value in zip(first, second)
        if not _is_missing(first_value) and not _is_missing(second_value)
    ]
    if len(pairs) == 0:
        raise ValueError(
            f"Cannot calculate agreement between '{first_column}' and '{second_column}': "
            "there are no rows where both columns have a value."
        )
    return pairs


def _is_missing(value: object) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _agreement_rate(pairs: List[Tuple[object, object]]) -> float:
    return sum(1 for first_value, second_value in pairs if first_value == second_value) / len(pairs)


class AgreementRate(PairedLabelMetric, SingleValueMetric):
    """Calculate the share of rows where two label columns agree.

    Useful for measuring how often two raters, annotators, or labelling
    systems assign the same label to the same item. Rows where either
    column is missing are excluded.

    Example:
    ```python
    AgreementRate(first_column="rater_1", second_column="rater_2")
    ```
    """

    def _default_tests_with_reference(self, context: Context) -> List[BoundTest]:
        return [eq(Reference(relative=0.1)).bind_single(self.get_fingerprint())]


class AgreementRateCalculation(SingleValueCalculation[AgreementRate]):
    def calculate(self, context: "Context", current_data: Dataset, reference_data: Optional[Dataset]):
        return (
            self._calculate_value(current_data),
            None if reference_data is None else self._calculate_value(reference_data),
        )

    def display_name(self) -> str:
        return f"Agreement rate between '{self.metric.first_column}' and '{self.metric.second_column}'"

    def _calculate_value(self, dataset: Dataset):
        pairs = _paired_labels(dataset, self.metric.first_column, self.metric.second_column)
        return self.result(_agreement_rate(pairs))


class CohensKappa(PairedLabelMetric, SingleValueMetric):
    """Calculate Cohen's kappa between two label columns.

    Cohen's kappa measures agreement between two raters while correcting
    for the agreement expected by chance given each rater's label
    distribution. A value of 1 means perfect agreement, 0 means agreement
    no better than chance, and negative values mean systematic
    disagreement. Rows where either column is missing are excluded.

    When both columns are constant with the same label, the expected
    agreement is 1 and kappa is reported as 1.0, since the raters agree
    on every row.

    Example:
    ```python
    CohensKappa(first_column="rater_1", second_column="rater_2")
    ```
    """

    def _default_tests_with_reference(self, context: Context) -> List[BoundTest]:
        return [eq(Reference(relative=0.1)).bind_single(self.get_fingerprint())]


class CohensKappaCalculation(SingleValueCalculation[CohensKappa]):
    def calculate(self, context: "Context", current_data: Dataset, reference_data: Optional[Dataset]):
        return (
            self._calculate_value(current_data),
            None if reference_data is None else self._calculate_value(reference_data),
        )

    def display_name(self) -> str:
        return f"Cohen's kappa between '{self.metric.first_column}' and '{self.metric.second_column}'"

    def _calculate_value(self, dataset: Dataset):
        pairs = _paired_labels(dataset, self.metric.first_column, self.metric.second_column)
        total = len(pairs)
        observed = _agreement_rate(pairs)
        first_counts = Counter(first_value for first_value, _ in pairs)
        second_counts = Counter(second_value for _, second_value in pairs)
        expected = sum(
            (first_counts[label] / total) * (second_counts[label] / total)
            for label in set(first_counts) | set(second_counts)
        )
        if expected >= 1.0:
            return self.result(1.0 if observed >= 1.0 else 0.0)
        return self.result((observed - expected) / (1.0 - expected))


class DisagreementCount(PairedLabelMetric, CountMetric):
    """Count the rows where two label columns disagree.

    Returns both the number of disagreeing rows and their share of the
    rows where both columns have a value. Rows where either column is
    missing are excluded.

    Example:
    ```python
    DisagreementCount(first_column="rater_1", second_column="rater_2")
    ```
    """

    def _default_tests_with_reference(self, context: Context) -> List[BoundTest]:
        return [
            eq(Reference(relative=0.1)).bind_count(self.get_fingerprint(), True),
            eq(Reference(relative=0.1)).bind_count(self.get_fingerprint(), False),
        ]


class DisagreementCountCalculation(CountCalculation[DisagreementCount]):
    def calculate(self, context: "Context", current_data: Dataset, reference_data: Optional[Dataset]):
        return (
            self._calculate_value(current_data),
            None if reference_data is None else self._calculate_value(reference_data),
        )

    def display_name(self) -> str:
        return f"Disagreements between '{self.metric.first_column}' and '{self.metric.second_column}'"

    def _calculate_value(self, dataset: Dataset):
        pairs = _paired_labels(dataset, self.metric.first_column, self.metric.second_column)
        disagreements = sum(1 for first_value, second_value in pairs if first_value != second_value)
        return self.result(disagreements, disagreements / len(pairs))
