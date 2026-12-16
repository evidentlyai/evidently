"""Inter rater agreement metrics for paired categorical labels.

These metrics compare two columns of categorical labels assigned to the
same rows, for example, labels produced by two LLM judges, or by an
LLM judge and a human reviewer, over an LLM evaluation dataset.

All metrics are deterministic: they are pure functions of the two label
columns and involve no sampling or model calls.
"""

import abc
from typing import Dict
from typing import Generic
from typing import List
from typing import NamedTuple
from typing import Optional
from typing import Tuple
from typing import TypeVar

import pandas as pd

from evidently.core.datasets import Dataset
from evidently.core.metric_types import CountCalculation
from evidently.core.metric_types import CountMetric
from evidently.core.metric_types import SingleValueCalculation
from evidently.core.metric_types import SingleValueMetric
from evidently.core.report import Context


class JudgeAgreementStats(NamedTuple):
    """Summary statistics of agreement between two label columns."""

    count: int
    """Number of rows where both labels are present."""
    agreements: int
    """Number of rows where the two labels are equal."""
    agreement_rate: float
    """Observed agreement: the share of rows where the two labels are equal."""
    expected_agreement: float
    """Agreement expected by chance given the two label distributions."""
    cohens_kappa: float
    """Cohen's kappa: observed agreement corrected for chance agreement.

    NaN when both raters assign every row to the same single label,
    where kappa is undefined because chance agreement is also perfect.
    """
    disagreements: Dict[Tuple[object, object], int]
    """Breakdown of disagreeing rows by (first label, second label) pair."""


def judge_agreement(first: pd.Series, second: pd.Series) -> JudgeAgreementStats:
    """Compute agreement statistics between two paired label series.

    Rows where either label is missing are excluded pairwise.

    Args:
    * `first`: Labels from the first rater (e.g. the first LLM judge).
    * `second`: Labels from the second rater (e.g. a second judge or
      human reference labels), aligned with `first` by row.

    Returns:
    * `JudgeAgreementStats` with the observed agreement rate, Cohen's
      kappa and the disagreement breakdown.

    Raises:
    * `ValueError` if the series have different lengths, or if no row
      has both labels present.
    """
    if len(first) != len(second):
        raise ValueError(f"Label columns must have the same length, got {len(first)} and {len(second)}")
    paired = pd.DataFrame({"first": first.reset_index(drop=True), "second": second.reset_index(drop=True)})
    paired = paired.dropna()
    count = len(paired)
    if count == 0:
        raise ValueError("Cannot compute agreement: no rows with both labels present")

    agreements = int((paired["first"] == paired["second"]).sum())
    agreement_rate = agreements / count

    # Plain dicts: a Series .get() with an integer label against a
    # string index resolves positionally instead of by label, which
    # invents marginals when the two sides carry different label types.
    first_counts = paired["first"].value_counts().to_dict()
    second_counts = paired["second"].value_counts().to_dict()
    labels = set(first_counts) | set(second_counts)
    expected_agreement = sum(
        (first_counts.get(label, 0) / count) * (second_counts.get(label, 0) / count) for label in labels
    )
    if expected_agreement >= 1.0:
        # Both raters assign every row to the same single label, so
        # observed agreement and chance agreement are both perfect and
        # kappa is undefined (the raw formula is 0 / 0 in this case).
        # Reporting NaN keeps constant raters from clearing a kappa
        # threshold on agreement that carries no discrimination, while
        # the observed agreement rate still reports 1.0. This matches
        # the undefined value scikit-learn reports for a single label.
        cohens_kappa = float("nan")
    else:
        cohens_kappa = (agreement_rate - expected_agreement) / (1.0 - expected_agreement)

    disagreeing = paired[paired["first"] != paired["second"]]
    # observed=True keeps the breakdown to pairs that actually occur:
    # with category dtype labels an unobserved groupby enumerates every
    # declared category combination, so unused categories would appear
    # as zero count pairs, agreeing pairs included.
    disagreements = {
        (first_label, second_label): int(n)
        for (first_label, second_label), n in sorted(
            disagreeing.groupby(["first", "second"], observed=True).size().items(),
            key=lambda item: (-item[1], str(item[0])),
        )
    }
    return JudgeAgreementStats(
        count=count,
        agreements=agreements,
        agreement_rate=agreement_rate,
        expected_agreement=float(expected_agreement),
        cohens_kappa=float(cohens_kappa),
        disagreements=disagreements,
    )


class JudgeAgreementMetric(SingleValueMetric):
    """Base class for metrics comparing two paired label columns."""

    first_column: str
    """Name of the column with labels from the first rater."""
    second_column: str
    """Name of the column with labels from the second rater."""


TJudgeAgreementMetric = TypeVar("TJudgeAgreementMetric", bound=JudgeAgreementMetric)


class JudgeAgreementCalculation(SingleValueCalculation[TJudgeAgreementMetric], Generic[TJudgeAgreementMetric]):
    def calculate(self, context: "Context", current_data: Dataset, reference_data: Optional[Dataset]):
        """Compute the metric value for the current dataset and, when given, the reference dataset."""
        return (
            self._calculate_value(current_data),
            None if reference_data is None else self._calculate_value(reference_data),
        )

    def _calculate_value(self, dataset: Dataset):
        """Compute the agreement statistics for one dataset and return the metric result."""
        stats = judge_agreement(
            dataset.column(self.metric.first_column).data,
            dataset.column(self.metric.second_column).data,
        )
        return self.result(self.extract_value(stats))

    @abc.abstractmethod
    def extract_value(self, stats: JudgeAgreementStats) -> float:
        """Return the value this metric takes from the agreement statistics."""
        raise NotImplementedError()


class AgreementRate(JudgeAgreementMetric):
    """Calculate the observed agreement rate between two label columns.

    The share of rows where the two raters assigned the same label.
    Useful as a first check of consistency between two LLM judges or
    between a judge and human reference labels.

    Example:
    ```python
    AgreementRate(first_column="judge_a", second_column="judge_b")
    ```
    """

    pass


class AgreementRateCalculation(JudgeAgreementCalculation[AgreementRate]):
    def extract_value(self, stats: JudgeAgreementStats) -> float:
        """Return the observed agreement rate from the agreement statistics."""
        return stats.agreement_rate

    def display_name(self) -> str:
        return f"Agreement rate between '{self.metric.first_column}' and '{self.metric.second_column}'"


class CohensKappa(JudgeAgreementMetric):
    """Calculate Cohen's kappa between two label columns.

    Cohen's kappa measures agreement between two raters corrected for
    the agreement expected by chance given their label distributions:
    1.0 is perfect agreement, 0.0 is chance level agreement, and
    negative values indicate agreement below chance. When both raters
    assign every row to the same single label, kappa is undefined and
    the value is NaN, so constant raters do not clear a kappa
    threshold; use AgreementRate for the observed agreement there.
    The report JSON export writes null for the undefined value, and
    a threshold check on it fails with a description saying the
    value is undefined.

    Example:
    ```python
    CohensKappa(first_column="judge_a", second_column="judge_b")
    ```
    """

    pass


class CohensKappaCalculation(JudgeAgreementCalculation[CohensKappa]):
    def extract_value(self, stats: JudgeAgreementStats) -> float:
        """Return Cohen's kappa from the agreement statistics."""
        return stats.cohens_kappa

    def display_name(self) -> str:
        return f"Cohen's kappa between '{self.metric.first_column}' and '{self.metric.second_column}'"


class DisagreementCount(CountMetric):
    """Count rows where two label columns disagree.

    Returns the number of disagreeing rows and their share of all rows
    where both labels are present. Rows where either label is missing
    are excluded.

    Example:
    ```python
    DisagreementCount(first_column="judge_a", second_column="judge_b")
    ```
    """

    first_column: str
    """Name of the column with labels from the first rater."""
    second_column: str
    """Name of the column with labels from the second rater."""


class DisagreementCountCalculation(CountCalculation[DisagreementCount]):
    def calculate(self, context: "Context", current_data: Dataset, reference_data: Optional[Dataset]):
        """Compute the disagreement count for the current dataset and, when given, the reference dataset."""
        return (
            self._calculate_value(current_data),
            None if reference_data is None else self._calculate_value(reference_data),
        )

    def _calculate_value(self, dataset: Dataset):
        """Compute the agreement statistics for one dataset and return the disagreement count and its share."""
        stats = judge_agreement(
            dataset.column(self.metric.first_column).data,
            dataset.column(self.metric.second_column).data,
        )
        disagreements = stats.count - stats.agreements
        return self.result(disagreements, disagreements / stats.count)

    def display_name(self) -> str:
        return f"Disagreements between '{self.metric.first_column}' and '{self.metric.second_column}'"


__all__: List[str] = [
    "AgreementRate",
    "AgreementRateCalculation",
    "CohensKappa",
    "CohensKappaCalculation",
    "DisagreementCount",
    "DisagreementCountCalculation",
    "JudgeAgreementStats",
    "judge_agreement",
]
