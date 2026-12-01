import numpy as np
import pandas as pd
import pyarrow as pa
import pytest

from evidently import DataDefinition
from evidently import Dataset
from evidently import Report
from evidently.presets import DataDriftPreset


def _make_data(rng: np.random.Generator, dtype, shift: int) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "base": rng.normal(size=200),
            "feature": pd.Series(rng.integers(0, 100, size=200) + shift).astype(dtype),
        }
    )


@pytest.mark.parametrize(
    "dtype",
    [
        "Int64",
        "Float64",
        pd.ArrowDtype(pa.int64()),
        pd.ArrowDtype(pa.float64()),
    ],
)
def test_data_drift_preset_with_numerical_extension_dtypes(dtype):
    rng = np.random.default_rng(0)
    definition = DataDefinition(numerical_columns=["base", "feature"])
    current = Dataset.from_pandas(_make_data(rng, dtype, shift=50), data_definition=definition)
    reference = Dataset.from_pandas(_make_data(rng, dtype, shift=0), data_definition=definition)

    result = Report([DataDriftPreset()]).run(current_data=current, reference_data=reference).dict()

    drift_values = {
        metric["config"]["column"]: metric["value"]
        for metric in result["metrics"]
        if metric["config"]["type"] == "evidently:metric_v2:ValueDrift"
    }
    assert set(drift_values) == {"base", "feature"}
    assert drift_values["feature"] < 0.05
