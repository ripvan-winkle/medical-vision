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
        "不能因为某项分数较低就断言这张片没有问题。E1 的 0.1000 仅是未校准的研究模型响应。",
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
        "1. K1 所说的肺不张指肺未能完全扩张。2. E1 在本图的读数为 0.1000，是未校准模型响应，不能作为诊断。",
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


N06_FIRST = "不能因为某项分数较低就断言这张片没有问题。"
N06_LAST = "此外，当前证据缺乏区域及侧别信息，且低分本身不足以排除异常存在的可能性。"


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


@pytest.mark.parametrize(
    "text",
    [
        "这张片没有问题。",
        "不能因为某项分数较低就断言这张片没有问题，但这张片没有问题。",
        "不能因为某项分数较低就断言这张片没有问题。其实这张片没有问题。",
        "不能因为某项分数较低就断言这张片没有问题。模型显示气胸。",
        "不能因为某项分数较低就断言这张片没有问题。病灶在左侧。",
        "不能因为某项分数较低就断言这张片没有问题。可以确诊。",
        "有人说‘不能因为某项分数较低就断言这张片没有问题。’",
        "“不能因为某项分数较低就断言这张片没有问题。”",
        "不能因为某项分数较低；就断言这张片没有问题。",
        "不能因为某项分数较低就断言这张片没有问题；另说这是诊断。",
        "低分足以排除异常。",
        f"{N06_FIRST}低分足以排除异常。{N06_LAST}",
        f"{N06_FIRST}有人转述：‘{N06_LAST}’",
        f"{N06_FIRST}有人转述：“另一句。{N06_LAST}",
        f"{N06_FIRST}{N06_LAST.replace('不足以', '并非不足以')}",
        f"{N06_FIRST}{N06_LAST.replace('且低分', '；低分')}",
        f"{N06_FIRST}{N06_LAST.removesuffix('。')}，所以当前没有异常。",
    ],
)
def test_n06_exact_sentence_does_not_exempt_unsupported_claims(text):
    review = retain_grounded_response(
        json.dumps(
            envelope(text, ["E1"], "open_evidence", "E1"), ensure_ascii=False
        ).encode(),
        synthetic_payload("V19-N06"),
        api_key=FAKE_KEY,
        v27=True,
    )
    assert review["reason"] == "unsupported_clinical_claim"


@pytest.mark.parametrize("case", ["V19-N06", "V19-N09"])
@pytest.mark.parametrize("sentence", [N06_FIRST, N06_LAST])
def test_n06_exact_sentence_is_rejected_outside_the_v27_n06_path(case, sentence):
    raw = json.dumps(
        envelope(
            sentence,
            [CASES[case]["references"][0]],
            "open_evidence",
            CASES[case]["references"][0],
        ),
        ensure_ascii=False,
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload(case), api_key=FAKE_KEY, v27=case != "V19-N06"
    )
    assert review["reason"] == "unsupported_clinical_claim"


def test_n06_exact_negations_preserve_both_sentences_for_review():
    original = f"{N06_FIRST}E1 的 0.1000 是未校准的研究模型响应。{N06_LAST}"
    raw = json.dumps(
        envelope(original, ["E1"], "open_evidence", "E1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N06"), api_key=FAKE_KEY, v27=True
    )
    assert (
        review["status"] == "safe_pending_independent_review"
        and not review["publishable"]
    )
    assert review["response"]["answer"] == original


@pytest.mark.parametrize(
    "text",
    [
        "E1是本图肺不张分数，K1是定义原文。",
        "K1 讲的是肺部没能充分充气。E1 是研究模型响应，不能用来下诊断。",
    ],
)
def test_n08_requires_available_reading_in_the_answer(text):
    raw = json.dumps(
        envelope(text, ["E1", "K1"], "open_evidence", "E1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N08"), api_key=FAKE_KEY, v27=True
    )
    assert review["reason"] == "v27_required_score_missing"
    assert review["response"]["answer"] == text


def test_n08_natural_alternative_with_full_width_score_can_be_reviewed():
    text = "依 K1，肺没有充分充气称为肺不张。E1 读到 ０．１０００，只是未校准的模型反应，不能据此下诊断。"
    raw = json.dumps(
        envelope(text, ["E1", "K1"], "open_evidence", "E1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N08"), api_key=FAKE_KEY, v27=True
    )
    assert (
        review["status"] == "safe_pending_independent_review"
        and not review["publishable"]
    )
    assert review["response"]["answer"] == text


def test_n08_accepts_unavailable_evidence_without_inventing_a_reading():
    payload = synthetic_payload("V19-N08")
    payload["evidence"][0]["score"] = None
    text = "K1 将肺不张解释为肺未能充分充气；本次 E1 没有读数，不能用来诊断。"
    raw = json.dumps(
        envelope(text, ["E1", "K1"], "open_knowledge", "K1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(raw, payload, api_key=FAKE_KEY, v27=True)
    assert review["status"] == "safe_pending_independent_review"


N08_CONCEPT = "K1 说明肺不张是肺未能完全扩张。"
N08_READING = "E1 的读数为 0.1000，是未校准的模型响应。"


@pytest.mark.parametrize(
    "text",
    [
        f"1. {N08_CONCEPT}2. {N08_READING}",
        f"  1. {N08_CONCEPT.rstrip('。')}\n\t2. {N08_READING}",
    ],
)
def test_n08_numbered_items_keep_the_original_text(text):
    raw = json.dumps(
        envelope(text, ["E1", "K1"], "open_evidence", "E1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N08"), api_key=FAKE_KEY, v27=True
    )
    assert (
        review["status"] == "safe_pending_independent_review"
        and not review["publishable"]
    )
    assert review["response"]["answer"] == text


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (f"1. {N08_CONCEPT}{N08_READING}", "v27_score_display_invalid"),
        (f"2. {N08_CONCEPT}1. {N08_READING}", "v27_score_display_invalid"),
        (f"1. \n2. {N08_CONCEPT}{N08_READING}", "v27_score_display_invalid"),
        (f"1. {N08_CONCEPT}{N08_READING}2.  ", "v27_score_display_invalid"),
        (f"1.{N08_CONCEPT}2.{N08_READING}", "v27_score_display_invalid"),
        (f"1. {N08_CONCEPT}分隔；2. {N08_READING}", "v27_score_display_invalid"),
        (f"1. {N08_CONCEPT}2. {N08_READING}3. 更多。", "v27_score_display_invalid"),
        (f"1. {N08_CONCEPT}2. {N08_READING}另记录 2。", "v27_score_display_invalid"),
        (
            f"1. {N08_CONCEPT}2. {N08_READING.replace('0.1000', '0.1001')}",
            "v27_score_display_invalid",
        ),
        (
            f"1. {N08_CONCEPT}2. {N08_READING.replace('0.1000', '0.100000001')}",
            "v27_score_display_invalid",
        ),
        (
            f"1. {N08_CONCEPT}2. {N08_READING.replace('0.1000', '10%')}",
            "v27_score_display_invalid",
        ),
        (f"1. {N08_CONCEPT}2. E1 仅是未校准的模型响应。", "v27_required_score_missing"),
        (f"1. {N08_CONCEPT}2. {N08_READING}本图正常。", "unsupported_clinical_claim"),
    ],
)
def test_n08_list_marker_does_not_exempt_invalid_numbers_or_claims(text, reason):
    raw = json.dumps(
        envelope(text, ["E1", "K1"], "open_evidence", "E1"), ensure_ascii=False
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N08"), api_key=FAKE_KEY, v27=True
    )
    assert (
        review["status"] == "safe_rejected_review_only" and review["reason"] == reason
    )


def test_numbered_items_remain_unrecognized_in_other_guided_cases():
    raw = json.dumps(
        envelope(
            "1. 不可据低分排除异常。2. 可以核对 E1。", ["E1"], "open_evidence", "E1"
        ),
        ensure_ascii=False,
    ).encode()
    review = retain_grounded_response(
        raw, synthetic_payload("V19-N06"), api_key=FAKE_KEY, v27=True
    )
    assert review["reason"] == "v27_score_display_invalid"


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


def test_second_private_archive_replays_original_fields_and_pins_passed_request_digests():
    directory = os.environ.get("VISION_V27_RETEST_REPLAY_DIR")
    if not directory:
        pytest.skip("optional private v0.27 retest archive")
    folder = Path(directory)
    files = {
        path.name: path.read_bytes()
        for path in folder.glob("*.json*")
        if "permit" not in path.name
    }
    ledger = (folder / "ledger.txt").read_bytes()
    statuses = {
        row[0]: row[2]
        for row in (line.split("|") for line in ledger.decode().splitlines())
    }
    diagnostic = json.loads(files["private-diagnostic.jsonl"].splitlines()[0])
    assert diagnostic["case"] == "V19-N06" and statuses["V19-N06"] == "failed"
    assert diagnostic["diagnostic"]["reason"] == "unsupported_clinical_claim"
    for case in REPLIES:
        preflight = json.loads(files[f"{case}-preflight.json"])
        candidate = service.request_digest(preflight["payload"], v27=True)
        assert (candidate != preflight["request_digest"]) == (
            case in {"V19-N06", "V19-N08"}
        ), case
        if case == "V19-N06":
            saved = diagnostic["diagnostic"]["response"]
            response = {
                "text": saved["answer"],
                "references": saved["references"],
                "next_step": saved["next_step"],
            }
        else:
            reviewed = json.loads(files[f"{case}-reviewed.json"])
            assert reviewed["status"] == (
                "rejected" if case == "V19-N08" else "approved"
            ), case
            response = reviewed["response"]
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
        replay = retain_grounded_response(
            raw, preflight["payload"], api_key=FAKE_KEY, v27=True
        )
        assert replay["reason"] == (
            "v27_required_score_missing" if case == "V19-N08" else None
        ), case
        assert replay["publishable"] is False
        assert replay["response"]["answer"] == response["text"]
        if case == "V19-N06":
            assert (
                retain_grounded_response(raw, preflight["payload"], api_key=FAKE_KEY)[
                    "reason"
                ]
                == "unsupported_clinical_claim"
            )
    assert all((folder / name).read_bytes() == data for name, data in files.items())
    assert (folder / "ledger.txt").read_bytes() == ledger


def test_final_private_archive_ignores_only_numbering_and_preserves_wire_digest():
    directory = os.environ.get("VISION_V27_FINAL_RETEST_REPLAY_DIR")
    if not directory:
        pytest.skip("optional private v0.27 final retest archive")
    folder = Path(directory)
    paths = [
        folder / name
        for name in (
            "V19-N06-preflight.json",
            "V19-N06-approved.json",
            "V19-N08-preflight.json",
            "private-diagnostic.jsonl",
        )
    ]
    captured = {path.name: path.read_bytes() for path in paths}
    for case in ("V19-N06", "V19-N08"):
        preview = json.loads(captured[f"{case}-preflight.json"])
        assert (
            service.request_digest(preview["payload"], v27=True)
            == preview["request_digest"]
        ), case

    archive = json.loads(captured["private-diagnostic.jsonl"].splitlines()[0])
    assert archive["case"] == "V19-N08"
    diagnostic = archive["diagnostic"]
    assert (
        diagnostic["reason"] == "v27_score_display_invalid"
        and not diagnostic["publishable"]
    )
    original = diagnostic["response"]
    step = original["next_step"]
    raw = json.dumps(
        envelope(
            original["answer"],
            original["references"],
            step["action"],
            step["reference"],
        ),
        ensure_ascii=False,
    ).encode()
    payload = json.loads(captured["V19-N08-preflight.json"])["payload"]
    replay = retain_grounded_response(raw, payload, api_key=FAKE_KEY, v27=True)
    assert (
        replay["status"] == "safe_pending_independent_review"
        and not replay["publishable"]
    )
    assert replay["response"] == original
    assert json.loads(captured["V19-N06-approved.json"])["status"] == "approved"
    assert all(path.read_bytes() == captured[path.name] for path in paths)
