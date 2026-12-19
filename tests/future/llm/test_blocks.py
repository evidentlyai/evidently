import pytest

from evidently.llm.utils.blocks import JsonOutputFormatBlock
from evidently.llm.utils.blocks import find_largest_json
from evidently.llm.utils.errors import LLMResponseParseError


def test_find_largest_json_nested_objects():
    text = 'Here is the response:\n```json\n{"a": {"b": {"c": 1}}, "status": "ok"}\n```'
    assert find_largest_json(text) == {"a": {"b": {"c": 1}}, "status": "ok"}


def test_find_largest_json_braces_in_strings():
    assert find_largest_json('Result: {"code": "if (x) {"} end') == {"code": "if (x) {"}
    assert find_largest_json('Result: {"code": "closing }"} end') == {"code": "closing }"}


def test_find_largest_json_multiple_objects():
    text = 'First {"small": 1} and then {"larger": {"nested": {"value": 42}}}'
    assert find_largest_json(text) == {"larger": {"nested": {"value": 42}}}


def test_find_largest_json_preceding_stray_brace():
    text = 'Note {not json and another { before {"a": {"b": {"c": 2}}}'
    assert find_largest_json(text) == {"a": {"b": {"c": 2}}}


def test_find_largest_json_no_valid_json():
    assert find_largest_json("No json object here {invalid}") is None


def test_json_output_format_block_parse_response():
    block = JsonOutputFormatBlock(fields={"result": "result object"})
    wrapped = 'Sure!\n```json\n{"result": {"inner": {"score": 0.95}}}\n```'
    assert block.parse_response(wrapped) == {"result": {"inner": {"score": 0.95}}}

    with pytest.raises(LLMResponseParseError):
        block.parse_response("Not valid JSON at all")
