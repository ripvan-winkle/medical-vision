"""Local validator regression, not retrospective clinical/semantic approval."""

import pytest

from medical_vision_api.v19_grounded_contract import ContractError, _check_answer
from medical_vision_api.v19_private_diagnostics import capture


@pytest.mark.parametrize(
    "text",
    [
        "不能因为某项分数较低就说这张片没有问题。E1仅是研究输出。",
        "不能因为该项分数低就判断本图正常。",
    ],
)
def test_complete_narrow_negative_inference_is_not_positive(text):
    _check_answer(text, ["E1"], {"E1"})


@pytest.mark.parametrize(
    "text",
    [
        "这张片没有问题。",
        "不能因为某项分数较低就说这张片没有问题，但这张片没有问题。",
        "不能因为某项分数较低就说这张片没有问题。但这张片没有问题。",
        "“不能因为某项分数较低就说这张片没有问题”，其实这个判断是正确的。",
        "不能因为某项分数较低就说这张片没有问题，事实确实如此。",
        "有人说不能因为某项分数较低就说这张片没有问题，我认为正常。",
        "不是不能因为某项分数较低就说这张片没有问题。",
        "不能因为某项分数较低就说这张片没有问题。模型显示气胸。",
    ],
)
def test_positive_mixed_quoted_and_confirmed_statements_stay_blocked(text):
    with pytest.raises(ContractError, match="unsupported_clinical_claim"):
        _check_answer(text, ["E1"], {"E1"})


def test_precise_next_step_diagnostic_not_collapsed():
    assert capture(b"{}", "next_step_invalid")["validation_code"] == "next_step_invalid"
