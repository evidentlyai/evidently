from typing import Any
from typing import Dict
from typing import List
from typing import Optional
from typing import Union

import numpy as np
import pandas as pd

from evidently.core.datasets import AnyDescriptorTest
from evidently.core.datasets import Dataset
from evidently.core.datasets import DatasetColumn
from evidently.core.datasets import Descriptor
from evidently.legacy.core import ColumnType
from evidently.legacy.options.base import Options


class TextLength(Descriptor):
    """Compute the length of text in each row of a column."""

    column_name: str
    """Name of the text column to measure."""

    def __init__(self, column_name: str, alias: Optional[str] = None, tests: Optional[List[AnyDescriptorTest]] = None):
        self.column_name: str = column_name
        super().__init__(alias=alias or "text_length", tests=tests)

    def generate_data(self, dataset: "Dataset", options: Options) -> Union[DatasetColumn, Dict[str, DatasetColumn]]:
        """Compute text length for each row."""
        column_items_lengths = dataset.as_dataframe()[self.column_name].apply(_apply)
        return DatasetColumn(type=ColumnType.Numerical, data=column_items_lengths)

    def list_input_columns(self) -> Optional[List[str]]:
        """Return list of required input column names."""
        return [self.column_name]


def _apply(value: Any):
    """Compute length of value, returning 0 for None, NaN, or pandas NA."""
    if (
        value is None
        or value is pd.NA
        or value is pd.NaT
        or (isinstance(value, (float, np.floating)) and np.isnan(value))
    ):
        return 0
    return len(value)
