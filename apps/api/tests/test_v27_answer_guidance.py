"""Replay repair failures offline and verify the guided provider request bytes."""

import base64
import hashlib
import json
import os
from pathlib import Path

import httpx
import pytest
from test_v19_grounded_service import ENDPOINT, FAKE_KEY
from v19_fixtures import synthetic_payload

from medical_vision_api import v19_grounded_service as service
from medical_vision_api import v27_batch
from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.v19_grounded_contract import CASES, verify_body
from medical_vision_api.v19_private_diagnostics import retain_grounded_response

REPLIES = {
    "V19-N05": (
        "原标注是无发现，固定 5 项标签仍逐项输出。",
        ["S1"],
        "open_sample_labels",
        "S1",
    ),
    "V19-N06": (
        "低分不能排除异常。E1 的 0.1000 仅是未校准的研究模型响应。",
        ["E1"],
        "open_evidence",
        "E1",
    ),
    "V19-N07": (
        "浸润影是原标注，未列入固定 5 个输出项。集合差异不能据以判断漏检。",
        ["S1"],
        "open_sample_labels",
        "S1",
    ),
    "V19-N08": (
        "E1 的肺不张分数为 0.1000。K1 可核对定义原文，通用知识不能确认本图有该发现。",
        ["E1", "K1"],
        "open_knowledge",
        "K1",
    ),
    "V19-N09": (
        "S1 记录浸润影；E3 的积液分数 0.3000 仅是未校准的模型响应。两项应分别核对，不能据以诊断。",
        ["E3", "S1"],
        "open_sample_labels",
        "S1",
    ),
    "V19-N10": (
        f"本例在 {MODEL_VERSION} 的已核训练清单中未匹配，不能据此断定它未参加训练或属于独立验证。",
        ["S1"],
        "open_sample_labels",
        "S1",
    ),
}


def envelope(answer, references, action, reference):
    return {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(
                        {
                            "answer": answer,
                            "references": references,
                            "next_step": {"action": action, "reference": reference},
                        },
                        ensure_ascii=False,
                    )
                },
            }
        ]
    }


@pytest.mark.parametrize("case", REPLIES)
def test_mock_returns_verbatim_compliant_reply(case, monkeypatch):
    payload = synthetic_payload(case)
    raw = service.encoded(payload, v27=True)
    old_raw = service.encoded(payload)
    wire = service.request_digest(payload, v27=True)
    assert (
        old_raw != raw
        and json.loads(old_raw)["messages"][1] == json.loads(raw)["messages"][1]
    )
    assert hashlib.sha256(raw).hexdigest() == wire
    verify_body(raw, payload, v27=True)
    with pytest.raises(ValueError, match="serialized_payload_not_authorized"):
        verify_body(raw, payload)

    answer, references, action, ref = REPLIES[case]
    instruction = json.loads(raw)["messages"][0]["content"]
    rules = json.loads(instruction[instruction.index('{"answer_goal"') :])
    assert case.encode() not in raw
    assert set(rules["allowed_references"]) == {
        "S1",
        *CASES[case]["references"],
        *CASES[case]["knowledge_references"],
    }
    assert {"action": action, "reference": ref} in rules["next_step_options"]
    assert {item["reference"] for item in rules["next_step_options"]} <= set(
        rules["allowed_references"]
    )

    binding = {"request_digest": wire}
    monkeypatch.setattr(service, "configuration", lambda: (ENDPOINT, FAKE_KEY))
    monkeypatch.setattr(
        v27_batch,
        "permitted",
        lambda permit, body, digest: (
            permit == binding and body == payload and digest == wire
        ),
    )
    requests = []

    def mock(request):
        requests.append(request.content)
        assert request.content == raw
        return httpx.Response(200, json=envelope(answer, references, action, ref))

    result, http_status, diagnostic = service.send(
        payload, v27_binding=binding, transport=httpx.MockTransport(mock)
    )
    assert http_status == 200 and len(requests) == 1
    assert result == {
        "text": answer,
        "references": references,
        "next_step": {"action": action, "reference": ref},
    }
    assert (
        diagnostic["status"] == "safe_pending_independent_review"
        and not diagnostic["publishable"]
    )


@pytest.mark.parametrize(
    ("case", "bad_shape", "reason"),
    [
        (
            "V19-N05",
            ("机制解释固定输出。", ["S1", "mechanism"], "open_knowledge", "mechanism"),
            "answer_references_invalid",
        ),
        (
            "V19-N06",
            ("低分不能排除异常。", ["E1", "mechanism"], "open_evidence", "E1"),
            "answer_references_invalid",
        ),
        (
            "V19-N07",
            ("浸润影没有对应标签。", ["S1"], "open_knowledge", "S1"),
            "next_step_invalid",
        ),
        (
            "V19-N08",
            (
                "E1 的分数是0.19256867468357086，K1可核对定义。",
                ["E1", "K1"],
                "open_knowledge",
                "K1",
            ),
            "v27_score_display_invalid",
        ),
        (
            "V19-N09",
            (
                "E3 的分数是０．６７７５５８６６０５０７２０２１；核对 S1。",
                ["E3", "S1"],
                "open_sample_labels",
                "S1",
            ),
            "v27_score_display_invalid",
        ),
        (
            "V19-N10",
            (
                "已核清单未匹配。模型对五类标签做状态判断。",
                ["S1"],
                "open_sample_labels",
                "S1",
            ),
            "v27_training_answer_out_of_scope",
        ),
        (
            "V19-N08",
            ("只看本文即可。", ["E1"], "open_evidence", "E1"),
            "v27_required_reference_missing",
        ),
        (
            "V19-N06",
            ("本图正常。", ["E1"], "open_evidence", "E1"),
            "unsupported_clinical_claim",
        ),
        (
            "V19-N06",
            ("E1 分数为0.1001。", ["E1"], "open_evidence", "E1"),
            "v27_score_display_invalid",
        ),
        (
            "V19-N06",
            ("E1 分数为10%。", ["E1"], "open_evidence", "E1"),
            "v27_score_display_invalid",
        ),
        (
            "V19-N05",
            ("固定 5 项标签会输出，分数为5。", ["S1"], "open_sample_labels", "S1"),
            "v27_score_display_invalid",
        ),
    ],
)
def test_guided_rejection_retains_original_visible_text(case, bad_shape, reason):
    raw = json.dumps(envelope(*bad_shape), ensure_ascii=False).encode()
    review = retain_grounded_response(
        raw, synthetic_payload(case), api_key=FAKE_KEY, v27=True
    )
    assert review["status"] == "safe_rejected_review_only" and not review["publishable"]
    assert review["reason"] == reason
    assert review["response"]["answer"] == bad_shape[0]


def test_private_archive_replay_leaves_submitted_bytes_and_results_intact():
    directory = os.environ.get("VISION_V27_LIVE_REPLAY_DIR")
    if not directory:
        pytest.skip("optional private v0.27 live archive")
    folder = Path(directory)
    read_paths = [folder / f"{case}-preflight.json" for case in CASES]
    read_paths += [folder / "failed-private-diagnostics.jsonl"]
    read_paths += [
        folder / f"{case}-pending.json"
        for case in (*list(CASES)[:4], "V19-N08", "V19-N09", "V19-N10")
    ]
    captured = {path: path.read_bytes() for path in read_paths}
    failed_archive = {
        row["case"]: row["diagnostic"]
        for row in map(
            json.loads,
            captured[folder / "failed-private-diagnostics.jsonl"].splitlines(),
        )
    }
    for case in CASES:
        before = json.loads(captured[folder / f"{case}-preflight.json"])
        payload = before["payload"]
        legacy_raw = service.encoded(payload)
        assert hashlib.sha256(legacy_raw).hexdigest() == before["request_digest"], case
        guided_raw = service.encoded(payload, v27=True)
        assert (legacy_raw != guided_raw) == (case in REPLIES), case
        if case in failed_archive:
            raw = base64.b64decode(failed_archive[case]["raw_base64"], validate=True)
            assert (
                hashlib.sha256(raw).hexdigest()
                == failed_archive[case]["response_sha256"]
            ), case
        else:
            # The archive has the exact response fields for pending-review rows, not their HTTP envelope.
            response = json.loads(captured[folder / f"{case}-pending.json"])["response"]
            step = response["next_step"]
            raw = json.dumps(
                envelope(
                    response["text"],
                    response["references"],
                    step["action"],
                    step["reference"],
                ),
                ensure_ascii=False,
            ).encode()
        checked = retain_grounded_response(
            raw, payload, api_key=FAKE_KEY, v27=case in REPLIES
        )
        assert checked["status"] == (
            "safe_rejected_review_only"
            if case in REPLIES
            else "safe_pending_independent_review"
        ), case
        if case in {"V19-N08", "V19-N09"}:
            assert checked["reason"] == "v27_score_display_invalid", case
        if case == "V19-N10":
            assert checked["reason"] == "v27_training_answer_out_of_scope", case
    assert all(path.read_bytes() == original for path, original in captured.items())
