import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from medical_vision_api.explainer import ExplainerConfig
from medical_vision_api.research_generation import (
    Citation,
    GenerationError,
    GenerationServices,
    Grant,
    GrantBook,
    QwenAdapter,
    followup_answer,
    overview_generation,
    payload_digest,
)
from medical_vision_api.run_contract import evidence_items

EVIDENCE = evidence_items([0.12, None, 0.433, 0.6576, 0.55])
REFERENCE_TEXT = "E4 的本次模型响应是 0.6576。该值未经校准，仅供研究。"
CITATION = Citation("K1", "研究说明", "模型响应不能判定单张影像是否存在该发现。", "https://example.org/research", "fixture")


def grant(owner, run, mode, purpose, payload, *, expired=False):
    return Grant(str(owner), str(run), mode, purpose, payload_digest(payload),
                 datetime.now(UTC) + timedelta(minutes=-1 if expired else 10))


def test_qwen_wire_overview_uses_verified_text_and_single_approval():
    payload = {"evidence": EVIDENCE}
    calls = []

    def mock(request):
        sent = json.loads(request.content)["messages"]
        assert "每句" in sent[0]["content"] and "highlights 的每个 E 编号" in sent[0]["content"]
        calls.append(json.loads(sent[1]["content"]))
        assert request.url.host == "dashscope.aliyuncs.com"
        assert request.url.path == "/compatible-mode/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps({"evidence": EVIDENCE, "highlights": ["E4"], "text": REFERENCE_TEXT})}}]})

    qwen = QwenAdapter(
        ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-flash", "test-fixture"),
        transport=httpx.MockTransport(mock),
    )
    services = GenerationServices(GrantBook([grant("owner", "run", "qwen", "overview", payload)]), qwen=qwen)
    assert overview_generation(services, "other", "run", EVIDENCE)["reason"] == "not_authorized"
    result = overview_generation(services, "owner", "run", EVIDENCE)
    assert result["origin"] == "isolated" and result["text"] == REFERENCE_TEXT
    assert result["evidence"] == EVIDENCE
    assert overview_generation(services, "owner", "run", EVIDENCE)["reason"] == "not_authorized"
    assert calls == [{"evidence": EVIDENCE}]


@pytest.mark.parametrize("claim", [
    "E4 的响应为 0.9999。", "E1 的响应为 0.6576。", "E9 的响应为 0.6576。",
    "影像发现气胸，证据 E4。", "E4 意味着患病概率为 65%。",
    "E4 的响应为 0.6576。这是合成输入的模型响应。",
])
def test_overview_falls_back_on_unsupported_prose(claim):
    payload = {"evidence": EVIDENCE}
    services = GenerationServices(
        GrantBook([grant("owner", "run", "qwen", "overview", payload)]),
        isolated={"qwen": lambda *_: {"evidence": EVIDENCE, "highlights": ["E4"], "text": claim}},
    )
    result = overview_generation(services, "owner", "run", EVIDENCE)
    assert result["status"] == "fallback" and result["reason"] == "invalid_output"
    assert "text" not in result


def test_knowledge_text_uses_only_separately_matched_sources():
    services = GenerationServices(GrantBook(), isolated={"knowledge": lambda *_: None}, isolated_catalog=(CITATION,))
    body = {"kind": "knowledge", "references": ["E4"], "literature": ["K1"],
            "text": "本次 E4 的数值为 0.6576。[K1] 说明模型响应无法判定单张影像的发现。"}
    answer = followup_answer(services, "knowledge", {"answer": body, "matched_sources": ["K1"]}, EVIDENCE)
    assert answer["text"] == body["text"] and answer["literature"] == [CITATION.snapshot()]
    assert answer["evidence"] == [EVIDENCE[3]]
    with pytest.raises(GenerationError, match="invalid_output"):
        followup_answer(services, "knowledge", {"answer": body, "matched_sources": []}, EVIDENCE)
    with pytest.raises(GenerationError, match="invalid_output"):
        followup_answer(services, "knowledge", {
            "answer": {**body, "text": "分数请看模型响应。"}, "matched_sources": ["K1"],
        }, EVIDENCE)
    empty = followup_answer(services, "knowledge", {
        "answer": {"kind": "no_basis", "references": [], "literature": [], "text": "现有资料不足。"},
        "matched_sources": [],
    }, EVIDENCE)
    assert empty["zero_hits"] and not empty["literature"] and not empty["references"]


def test_grant_binds_expiry_mode_purpose_payload_and_service():
    payload = {"evidence": EVIDENCE}
    calls = []
    book = GrantBook([
        grant("owner", "run", "qwen", "overview", payload, expired=True),
        grant("owner", "run", "qwen", "followup", payload),
    ])
    services = GenerationServices(book, isolated={"qwen": lambda *args: calls.append(args)})
    for args in [
        ("owner", "run", "qwen", "overview", payload),
        ("owner", "other-run", "qwen", "followup", payload),
        ("owner", "run", "qwen", "followup", {**payload, "question": "新增内容？"}),
        ("owner", "run", "knowledge", "followup", payload),
    ]:
        with pytest.raises(GenerationError):
            services.invoke(*args)
    assert calls == []
    services.invoke("owner", "run", "qwen", "followup", payload)
    assert len(calls) == 1


def test_limitations_need_visible_evidence_reference():
    services = GenerationServices(GrantBook(), isolated={"qwen": lambda *_: None})
    proposal = {"kind": "limitations", "references": ["E4"], "literature": [],
                "text": "这次未校准，仅供研究。"}
    with pytest.raises(GenerationError, match="invalid_output"):
        followup_answer(services, "qwen", proposal, EVIDENCE)
    proposal["text"] = "E4 反映该标签的未校准模型响应，仅供研究。"
    assert followup_answer(services, "qwen", proposal, EVIDENCE)["text"] == proposal["text"]


def test_qwen_old_provider_prose_is_rejected_on_local_transport_replay():
    from pathlib import Path

    lead = Path(__file__).resolve().parents[3] / "storage/v36-acceptance/lead"
    names = ("overview-parsed-provider-response.json", "turn-1-parsed-provider-response.json")
    if not all((lead / name).is_file() for name in names):
        pytest.skip("original Lead replay artifacts are available only in the local ignored evidence directory")
    overview, turn = (json.loads((lead / name).read_text()) for name in names)
    evidence = overview["evidence"]
    envelope = iter((overview, turn))
    calls = []

    def mock(request):
        calls.append(json.loads(json.loads(request.content)["messages"][1]["content"]))
        return provider_response(next(envelope))

    overview_input = {"evidence": evidence}
    turn_input = {"question": "E3 的研究分数怎么读？", "evidence": evidence, "history": []}
    services = mock_services(mock, [
        grant("owner", "run", "qwen", "overview", overview_input),
        grant("owner", "run", "qwen", "followup", turn_input),
    ])
    result = overview_generation(services, "owner", "run", evidence)
    assert result == {"status": "fallback", "reason": "invalid_output", "mode": "qwen", "origin": "isolated"}
    actual = services.invoke("owner", "run", "qwen", "followup", turn_input)
    assert actual["text"] == turn["text"]
    with pytest.raises(GenerationError, match="invalid_output"):
        followup_answer(services, "qwen", actual, evidence)
    assert calls == [overview_input, turn_input]


def provider_response(proposal):
    return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
        "message": {"content": json.dumps(proposal, ensure_ascii=False)}}]})


def mock_services(handler, approvals):
    adapter = QwenAdapter(
        ExplainerConfig("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-flash", "test-fixture"),
        transport=httpx.MockTransport(handler),
    )
    return GenerationServices(GrantBook(approvals), qwen=adapter)


def test_qwen_short_prompt_examples_and_equivalent_decimal_pass_the_wire_adapter():
    evidence = evidence_items([0.125, None, 0.625, 0.25, None])
    overview_input = {"evidence": evidence}
    turn_input = {"question": "E3 的研究分数怎么读？", "evidence": evidence, "history": []}
    score_reply = "E3 对应积液，本次模型分数为 0.625。该读数未经校准，仅供研究。"
    continuation_input = {
        "question": "刚才的读数为什么不是患病概率？",
        "evidence": evidence,
        "history": [{"question": turn_input["question"], "answer": score_reply}],
    }
    calls = []

    def mock(request):
        messages = json.loads(request.content)["messages"]
        prompt = messages[0]["content"]
        wire = json.loads(messages[1]["content"])
        calls.append(wire)
        assert "1–3 句" in prompt and "每句写支持它的 E 编号" in prompt
        assert "禁止排名" in prompt and "真实世界验证" in prompt
        if wire == overview_input:
            example = json.loads(prompt.rsplit("以下 JSON 仅示例，应用本次输入重新填写：", 1)[1])
        else:
            score_example, limitation_example = prompt.split("读取分数：", 1)[1].split("解释分数限制：", 1)
            if wire == continuation_input:
                assert "只围绕该项回答" in prompt
                example = json.loads(limitation_example)
                assert example["kind"] == "limitations"
                return provider_response({**example, "references": ["E3"], "text": example["text"].replace("E4", "E3")})
            example = json.loads(score_example)
        assert "0.6250" in example["text"]
        return provider_response({**example, "text": example["text"].replace("0.6250", "0.625")})

    services = mock_services(mock, [
        grant("owner", "run", "qwen", "overview", overview_input),
        grant("owner", "run", "qwen", "followup", turn_input),
        grant("owner", "run", "qwen", "followup", continuation_input),
    ])
    result = overview_generation(services, "owner", "run", evidence)
    assert result["status"] == "generated" and result["origin"] == "isolated"
    assert result["text"] == "E3 的本次模型分数为 0.625。该读数未经校准，仅供研究。"
    proposal = services.invoke("owner", "run", "qwen", "followup", turn_input)
    result = followup_answer(services, "qwen", proposal, evidence)
    assert result["text"] == score_reply
    assert result["evidence"] == [evidence[2]]
    continuation = services.invoke("owner", "run", "qwen", "followup", continuation_input)
    result = followup_answer(services, "qwen", continuation, evidence)
    assert result["evidence"] == [evidence[2]] and "不是患病概率" in result["text"]
    assert calls == [overview_input, turn_input, continuation_input]


@pytest.mark.parametrize("prose", [
    "E3 分数为 1.01。",
    "E3 分数为 0.62501。",
    "E3 分数为 62.5%。",
    "E3 分数为 0.625‰。",
    "E3 分数为 6.25e-1。",
    "E3 分数为 0,625。",
    "分数为 0.625。E3 记录了一个分数。",
    "E3 分数为 0.625，为本次最高。",
    "E3 分数为 0.625。该读数未经校准，模型的结果可信。",
    "E3 分数为 0.625，未做真实世界验证。",
    "E3 分数为 0.625，无标准参考区间。",
    "E3 分数为 0.625。该值未经校准。仅供研究。不能用于诊断。",
])
def test_qwen_decimal_equivalence_does_not_loosen_the_evidence_boundary(prose):
    evidence = evidence_items([0.125, None, 0.625, 0.25, None])
    output = {"kind": "scores", "references": ["E3"], "literature": [], "text": prose}
    with pytest.raises(GenerationError, match="invalid_output"):
        followup_answer(None, "qwen", output, evidence)


@pytest.mark.parametrize(("question", "expected", "terms"), [
    ("请解释肺不张、心影增大、胸腔积液、气胸和肿块分别是什么？", ["E1", "E2", "E3", "E4", "E5"], True),
    ("气胸和积液分别指什么？请先讲积液，再讲气胸。", ["E3", "E4"], True),
    ("肿块是什么意思？", ["E5"], True),
    ("E4 分数的含义是什么？", ["E4"], False),
    ("E3 分数和 E4 分数有什么区别？", ["E3", "E4"], False),
])
def test_five_label_concepts_mask_even_available_registered_scores(question, expected, terms):
    from medical_vision_api.research_generation import five_label_payload, term_question

    assert term_question(question) is terms
    by_ref = {item["reference"]: item for item in EVIDENCE}
    expected_evidence = [{**by_ref[ref], "score": None if terms else by_ref[ref]["score"]} for ref in expected]
    assert five_label_payload(None, "qwen", question, EVIDENCE, None, [], include_scores=True) == {
        "question": question, "evidence": expected_evidence,
    }


def test_targeted_qwen_does_not_change_an_unrelated_legacy_grant():
    from medical_vision_api.research_generation import FOLLOWUP_PROMPT

    payload = {"question": "气胸是什么意思？", "evidence": EVIDENCE, "history": []}
    prompts = []

    def mock(request):
        prompts.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
            "kind": "no_basis", "text": "现有依据不足。", "references": [], "literature": [],
        })}}]})

    adapter = QwenAdapter(ExplainerConfig(
        "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen3.8-flash", "fixture-only",
    ), transport=httpx.MockTransport(mock))
    services = GenerationServices(
        GrantBook([grant("legacy-owner", "other-run", "qwen", "followup", payload)]),
        qwen=adapter, five_label_followups=True,
        five_label_targets=frozenset({("owner", "scoped-run")}),
    )
    answer = services.invoke("legacy-owner", "other-run", "qwen", "followup", payload)
    assert answer["kind"] == "no_basis"
    assert prompts == [FOLLOWUP_PROMPT]
