import pandas as pd
import pytest

from evidently.legacy.metrics import ClassificationQualityByClass
from evidently.legacy.metrics.classification_performance.quality_by_class_metric import (
    ClassificationQualityByClassRenderer,
)
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.report import Report


@pytest.mark.parametrize("target_names", [None, {0: "zero", 1: "one", 2: "two", 3: "three"}])
def test_each_heatmap_labels_its_own_classes(target_names):
    current = pd.DataFrame({"target": [0, 1], "prediction": [0, 1]})
    reference = pd.DataFrame({"target": [1, 2, 3], "prediction": [1, 2, 3]})
    metric = ClassificationQualityByClass()
    Report(metrics=[metric]).run(
        reference_data=reference, current_data=current, column_mapping=ColumnMapping(target_names=target_names)
    )

    _, chart = ClassificationQualityByClassRenderer().render_html(metric)
    current_trace, reference_trace = chart.params["data"]
    for trace, classes in [(current_trace, [1, 0]), (reference_trace, [1, 2, 3])]:
        expected = [target_names[label] if target_names else str(label) for label in classes]
        assert list(trace["x"]) == expected
        assert all(len(row) == len(trace["x"]) for row in trace["z"])


def test_sorted_heatmap_keeps_roc_auc_with_its_class():
    data = pd.DataFrame(
        {
            "target": ["a", "b", "c", "a", "b", "c"],
            "c": [0.0, 0.1, 0.8, 0.0, 0.3, 0.1],
            "a": [0.8, 0.1, 0.1, 0.6, 0.1, 0.2],
            "b": [0.2, 0.8, 0.1, 0.4, 0.6, 0.7],
        }
    )
    metric = ClassificationQualityByClass()
    Report(metrics=[metric]).run(
        reference_data=data, current_data=data, column_mapping=ColumnMapping(prediction=["c", "a", "b"])
    )

    _, chart = ClassificationQualityByClassRenderer().render_html(metric)
    for trace in chart.params["data"]:
        assert list(trace["x"]) == ["a", "b", "c"]
        assert trace["y"][-1] == "roc-auc"
        assert list(trace["z"][-1]) == pytest.approx([1.0, 0.875, 0.8125])
