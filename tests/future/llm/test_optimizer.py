from unittest.mock import MagicMock

import pandas as pd
import pytest

from evidently import DataDefinition
from evidently import Dataset
from evidently.core.datasets import LLMClassification
from evidently.llm.optimization.optimizer import OptimizationConfigurationError
from evidently.llm.optimization.optimizer import OptimizerConfig
from evidently.llm.optimization.optimizer import OptimizerContext
from evidently.llm.optimization.optimizer import Params
from evidently.llm.optimization.prompts import PromptOptimizer


def test_optimizer_context_set_get_param():
    """Test setting and getting parameters in OptimizerContext."""
    ctx = OptimizerContext(config=OptimizerConfig(), params={}, runs=[])
    ctx.set_param("foo", 123)
    assert ctx.params["foo"] == 123
    ctx.locked = True
    # Should be able to get param when locked
    assert ctx.get_param("foo") == 123
    # Should raise if setting param when locked
    with pytest.raises(OptimizationConfigurationError):
        ctx.set_param("bar", 456)
    # Should raise if getting param when not locked
    ctx.locked = False
    with pytest.raises(OptimizationConfigurationError):
        ctx.get_param("foo")


def test_optimizer_context_missing_param():
    """Test error on missing param with custom message."""
    ctx = OptimizerContext(config=OptimizerConfig(), params={}, runs=[])
    ctx.locked = True
    with pytest.raises(OptimizationConfigurationError, match="missing!"):
        ctx.get_param("notfound", missing_error_message="missing!")


@pytest.mark.asyncio
async def test_optimizer_context_add_log_and_get_log():
    """Test adding and retrieving logs in OptimizerContext."""
    ctx = OptimizerContext(config=OptimizerConfig(), params={}, runs=[])
    log = MagicMock()
    log.id = "logid"
    log.message.return_value = "msg"
    run = await ctx.new_run()
    run.add_log(log)
    assert run.get_log("logid") == log
    with pytest.raises(KeyError):
        run.get_log("notfound")


@pytest.mark.parametrize(
    "shares",
    [
        {"train": 0.5, "val": None, "test": 0.5},
        {"train": None, "val": 0.5, "test": 0.5},
        {"train": 0.5, "test": 0.5, "val": None},
        {"train": 0.5, "test": 0.5},
    ],
)
def test_optimizer_allocates_all_rows_once_when_a_split_is_disabled(shares):
    dataset = Dataset.from_pandas(
        pd.DataFrame({"question": [f"Prompt {i}" for i in range(8)], "label": ["pass", "fail"] * 4}),
        data_definition=DataDefinition(llm=LLMClassification(input="question", target="label")),
    )
    optimizer = PromptOptimizer(name="test", strategy="feedback", data_split_shares=shares, seed=42)

    optimizer.set_input_dataset(dataset)

    llm_dataset = optimizer.context.params[Params.Dataset]
    enabled_splits = [name for name, share in shares.items() if share is not None]
    assert set(llm_dataset.split_masks) == set(enabled_splits)
    seen = set()
    for name in enabled_splits:
        rows = set(llm_dataset[name].input_values)
        assert len(rows) == 4
        assert not rows & seen
        seen.update(rows)
        assert llm_dataset[name].target.value_counts().to_dict() == {"pass": 2, "fail": 2}
    assert seen == set(dataset.column("question").data)
