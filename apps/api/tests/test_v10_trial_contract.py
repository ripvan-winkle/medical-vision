import json

import pytest

from medical_vision_api.run_contract import evidence_items
from medical_vision_api.v10_bailian_contract import SCORES, ContractError
from medical_vision_api.v10_trial_contract import (
    CASES,
    build_body,
    case_data,
    validate_trial_output,
    verify_body,
)


def test_exact_frozen_payloads_and_a01_lock():
    items = evidence_items(SCORES)
    for case, focus in CASES.items():
        payload = case_data(case, items, True, allow_existing_a01=True)
        assert payload["evidence"] == [items[int(focus[1:]) - 1]]
        assert payload["knowledge"][0]["reference"] == "K" + focus[1:]
        raw = json.dumps(build_body(payload), ensure_ascii=False).encode()
        if case == "V10-A01":
            with pytest.raises(ContractError, match="trial_not_authorized"):
                verify_body(raw, case, items, True)
        else:
            verify_body(raw, case, items, True)
            body = json.loads(raw)
            body["messages"][1]["content"] += " "
            with pytest.raises(ContractError):
                verify_body(json.dumps(body).encode(), case, items, True)
        with pytest.raises(ContractError):
            case_data(case, items, False)


@pytest.mark.parametrize("case,focus", list(CASES.items()))
def test_output_refs_and_lowercase_rejected(case, focus):
    def response(prose, refs):
        return {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps({"text": prose, "references": refs})
                    },
                }
            ]
        }

    refs = [focus, "K" + focus[1:]]
    assert validate_trial_output(response("仅供研究", refs), case)["references"] == refs
    for bad in ("附带 e99", "附带 ｋ９９"):
        with pytest.raises(ContractError):
            validate_trial_output(response(bad, refs), case)
