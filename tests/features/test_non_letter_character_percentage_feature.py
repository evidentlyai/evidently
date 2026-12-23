import pandas as pd

from evidently.legacy.features.non_letter_character_percentage_feature import NonLetterCharacterPercentage
from evidently.legacy.pipeline.column_mapping import ColumnMapping
from evidently.legacy.utils.data_preprocessing import create_data_definition


def test_non_letter_character_percentage():
    feature_generator = NonLetterCharacterPercentage(column_name="column_1", display_name="cl")
    data = pd.DataFrame(dict(column_1=["2Ad <4", "abc ", "144&&?1"]))
    result = feature_generator.generate_feature(
        data=data,
        data_definition=create_data_definition(None, data, ColumnMapping()),
    )

    assert result.equals(pd.DataFrame(dict(column_1=[100 * 3 / 6, 0, 100])))
    assert feature_generator.as_column().display_name == "cl"


def test_non_letter_character_percentage_missing_and_empty():
    feature_generator = NonLetterCharacterPercentage(column_name="column_1")
    data = pd.DataFrame(dict(column_1=["", None, "abc!"]))
    result = feature_generator.generate_feature(
        data=data,
        data_definition=create_data_definition(None, data, ColumnMapping()),
    )

    assert result.equals(pd.DataFrame(dict(column_1=[0, 0, 25.0])))
