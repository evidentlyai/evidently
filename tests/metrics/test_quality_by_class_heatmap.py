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
    for trace, classes in [(current_trace, [0, 1]), (reference_trace, [1, 2, 3])]:
        expected = {target_names[label] if target_names else str(label) for label in classes}
        assert set(trace["x"]) == expected
        assert all(len(row) == len(trace["x"]) for row in trace["z"])
