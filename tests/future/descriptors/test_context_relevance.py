import sys
import types

import numpy as np
import pandas as pd
import pytest

import evidently.descriptors._context_relevance as cr
from evidently.core.datasets import DatasetColumn
from evidently.legacy.core import ColumnType
from evidently.legacy.options.base import Options

TOPICS = ["cats", "rain", "tax"]


def _topic(text):
    return next(t for t in TOPICS if t in str(text))


class _FakeSentenceTransformer:
    def __init__(self, *args, **kwargs):
        pass

    def encode(self, texts):
        vectors = {t: np.eye(len(TOPICS))[i] for i, t in enumerate(TOPICS)}
        return np.array([vectors[_topic(x)] for x in texts])


class _FakeLLM:
    def __init__(self, *args, **kwargs):
        pass

    def run_batch_sync(self, requests):
        results = []
        for request in requests:
            text = "\n".join(message.content for message in request.messages)
            question = text.split("-----question_starts-----")[1].split("-----question_ends-----")[0]
            context = text.split("-----context_starts-----")[1].split("-----context_ends-----")[0]
            score = 0.9 if _topic(question) == _topic(context) else 0.1
            results.append({"category": "RELEVANT", "score": score, "reasoning": ""})
        return results


@pytest.fixture
def fake_models(monkeypatch):
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=_FakeSentenceTransformer)
    )
    monkeypatch.setattr(cr, "OpenAIWrapper", _FakeLLM)


SCORERS = {
    "semantic_similarity": cr.semantic_similarity_scoring,
    "llm": cr.llm_scoring,
}

# Row 1's second context is off-topic, so a wrong question/context pairing changes the scores.
QUESTIONS = ["about cats?", "about rain?", "about tax?"]
CONTEXTS = [["cats here"], ["rain here", "tax here"], ["tax here"]]
EXPECTED = {
    "semantic_similarity": [[1.0], [1.0, 0.5], [1.0]],
    "llm": [[0.9], [0.9, 0.1], [0.9]],
}
INDEXES = {
    "default": pd.RangeIndex(3),
    "unsorted": pd.Index([20, 10, 30]),
    "duplicate": pd.Index([5, 5, 7]),
    "named": pd.Index([20, 10, 30], name="id"),
    "named_input": pd.Index([20, 10, 30], name="input"),
}


def _score(method, index, context_name="context"):
    question = DatasetColumn(ColumnType.Text, pd.Series(QUESTIONS, index=index, name="question"))
    context = DatasetColumn(ColumnType.List, pd.Series(CONTEXTS, index=index, name=context_name))
    result = SCORERS[method](question, context, Options())
    pd.testing.assert_index_equal(result.data.index, index)
    return [[round(float(s), 2) for s in row] for row in result.data]


@pytest.mark.parametrize("method", list(SCORERS))
@pytest.mark.parametrize("index", list(INDEXES.values()), ids=list(INDEXES))
def test_scores_stay_on_their_rows(fake_models, method, index):
    assert _score(method, index) == EXPECTED[method]


@pytest.mark.parametrize("method", list(SCORERS))
@pytest.mark.parametrize("context_name", ["index", "level_0", "input"])
def test_context_column_name_does_not_matter(fake_models, method, context_name):
    assert _score(method, pd.Index([20, 10, 30]), context_name=context_name) == EXPECTED[method]
