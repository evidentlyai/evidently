from typing import List
from typing import Optional

import pandas as pd
import plotly.figure_factory as ff
import sklearn
from plotly import graph_objs as go
from plotly.subplots import make_subplots

from evidently.legacy.base_metric import InputData
from evidently.legacy.base_metric import MetricResult
from evidently.legacy.core import AllDict
from evidently.legacy.core import IncludeTags
from evidently.legacy.metric_results import DatasetColumns
from evidently.legacy.metrics.classification_performance.base_classification_metric import ThresholdClassificationMetric
from evidently.legacy.metrics.classification_performance.objects import ClassesMetrics
from evidently.legacy.metrics.classification_performance.objects import ClassificationReport
from evidently.legacy.model.widget import BaseWidgetInfo
from evidently.legacy.options.base import AnyOptions
from evidently.legacy.renderers.base_renderer import MetricRenderer
from evidently.legacy.renderers.base_renderer import default_renderer
from evidently.legacy.renderers.html_widgets import WidgetSize
from evidently.legacy.renderers.html_widgets import header_text
from evidently.legacy.renderers.html_widgets import plotly_figure
from evidently.legacy.utils.data_operations import process_columns


class ClassificationQuality(MetricResult):
    class Config:
        type_alias = "evidently:metric_result:ClassificationQuality"
        smart_union = True

    metrics: ClassesMetrics
    roc_aucs: Optional[List[float]]

    @property
    def metrics_dict(self):
        return self.dict(include={"metrics"}, exclude={"metrics": AllDict({"type"})})["metrics"]


class ClassificationQualityByClassResult(MetricResult):
    class Config:
        type_alias = "evidently:metric_result:ClassificationQualityByClassResult"
        field_tags = {
            "current": {IncludeTags.Current},
            "reference": {IncludeTags.Reference},
            "columns": {IncludeTags.Parameter},
        }
        smart_union = True

    columns: DatasetColumns
    current: ClassificationQuality
    reference: Optional[ClassificationQuality]

    def get_pandas(self) -> pd.DataFrame:
        dfs = []
        for field in ["current", "reference"]:
            value: Optional[ClassificationQuality] = getattr(self, field)
            if value is None:
                continue
            for class_value, class_metrics in value.metrics.items():
                df = class_metrics.get_pandas()
                df["class_value"] = class_value
                df["dataset"] = field
                dfs.append(df)
        return pd.concat(dfs)


class ClassificationQualityByClass(ThresholdClassificationMetric[ClassificationQualityByClassResult]):
    class Config:
        type_alias = "evidently:metric:ClassificationQualityByClass"

    def __init__(
        self,
        probas_threshold: Optional[float] = None,
        k: Optional[int] = None,
        options: AnyOptions = None,
    ):
        super().__init__(probas_threshold, k, options=options)

    def calculate(self, data: InputData) -> ClassificationQualityByClassResult:
        columns = process_columns(data.current_data, data.column_mapping)
        target, prediction = self.get_target_prediction_data(
            data.current_data,
            column_mapping=data.column_mapping,
        )
        metrics_matrix = ClassificationReport.create(
            target,
            prediction.predictions,
        ).classes

        current_roc_aucs = None
        if prediction.prediction_probas is not None:
            binaraized_target = (target.to_numpy().reshape(-1, 1) == list(prediction.prediction_probas.columns)).astype(
                int
            )
            current_roc_aucs = sklearn.metrics.roc_auc_score(
                binaraized_target, prediction.prediction_probas, average=None
            ).tolist()
            for idx, item in enumerate(list(prediction.prediction_probas.columns)):
                metrics_matrix[str(item)].roc_auc = current_roc_aucs[idx]
        reference_roc_aucs = None

        reference = None
        if data.reference_data is not None:
            ref_target, ref_prediction = self.get_target_prediction_data(
                data.reference_data,
                column_mapping=data.column_mapping,
            )
            ref_metrics = ClassificationReport.create(
                ref_target,
                ref_prediction.predictions,
            ).classes
            if ref_prediction.prediction_probas is not None:
                binaraized_target = (
                    ref_target.to_numpy().reshape(-1, 1) == list(ref_prediction.prediction_probas.columns)
                ).astype(int)
                reference_roc_aucs = sklearn.metrics.roc_auc_score(
                    binaraized_target, ref_prediction.prediction_probas, average=None
                ).tolist()
                for idx, item in enumerate(list(ref_prediction.prediction_probas.columns)):
                    ref_metrics[str(item)].roc_auc = reference_roc_aucs[idx]
            reference = ClassificationQuality(metrics=ref_metrics, roc_aucs=reference_roc_aucs)
        return ClassificationQualityByClassResult(
            columns=columns,
            current=ClassificationQuality(metrics=metrics_matrix, roc_aucs=current_roc_aucs),
            reference=reference,
        )


@default_renderer(wrap_type=ClassificationQualityByClass)
class ClassificationQualityByClassRenderer(MetricRenderer):
    def render_html(self, obj: ClassificationQualityByClass) -> List[BaseWidgetInfo]:
        metric_result = obj.get_result()
        columns = metric_result.columns
        current_metrics = metric_result.current.metrics_dict
        current_roc_aucs = metric_result.current.roc_aucs
        reference_metrics = metric_result.reference.metrics_dict if metric_result.reference is not None else None
        reference_roc_aucs = metric_result.reference.roc_aucs if metric_result.reference is not None else None

        display_names = (
            {str(label): name for label, name in columns.target_names.items()}
            if isinstance(columns.target_names, dict)
            else {}
        )
        shared_classes = set(current_metrics).intersection(reference_metrics or {})

        def build_trace(metrics: dict, roc_aucs: Optional[List[float]]) -> go.Heatmap:
            # Keep shared classes aligned, then put dataset-only classes at the end.
            labels = sorted(metrics, key=lambda label: (label not in shared_classes, str(label)))
            metrics_frame = pd.DataFrame(metrics, columns=labels)
            rows = ["precision", "recall", "f1"]
            y = ["precision", "recall", "f1-score"]
            if roc_aucs is not None and len(roc_aucs) > 2:
                # Use the ROC AUC keyed by class rather than the probability-column order.
                rows.append("roc_auc")
                y.append("roc-auc")
            z = metrics_frame.loc[rows].values
            return go.Heatmap(
                z=z,
                x=[display_names.get(str(label), str(label)) for label in labels],
                y=y,
                text=[[str(round(value, 3)) for value in row] for row in z],
                texttemplate="%{text}",
                coloraxis="coloraxis",
            )

        cols = 2 if reference_metrics is not None else 1
        subplot_titles = ["current", "reference"] if cols == 2 else [""]
        fig = make_subplots(rows=1, cols=cols, subplot_titles=subplot_titles, shared_yaxes=True)
        fig.add_trace(build_trace(current_metrics, current_roc_aucs), 1, 1)
        if reference_metrics is not None:
            fig.add_trace(build_trace(reference_metrics, reference_roc_aucs), 1, 2)
        fig.update_layout(coloraxis={"colorscale": "RdBu_r"})

        return [
            header_text(label="Quality Metrics by Class"),
            plotly_figure(figure=fig, title=""),
        ]


def _plot_metrics(columns: DatasetColumns, metrics_matrix: dict, title: str, size: WidgetSize):
    metrics_frame = pd.DataFrame(metrics_matrix)

    z = metrics_frame.iloc[:-1, :-3].values

    x = columns.target_names if columns.target_names else metrics_frame.columns.tolist()[:-3]

    y = ["precision", "recall", "f1-score"]

    # change each element of z to type string for annotations
    z_text = [[str(round(y, 3)) for y in x] for x in z]

    # set up figure
    fig = ff.create_annotated_heatmap(z, x=x, y=y, annotation_text=z_text, colorscale="bluered", showscale=True)
    fig.update_layout(xaxis_title="Class", yaxis_title="Metric")

    return plotly_figure(
        title=title,
        figure=fig,
        size=size,
    )
