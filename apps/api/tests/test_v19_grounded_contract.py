"""Offline-only gates; no provider calls or external content reads."""

import copy
import json

import pytest

from medical_vision_api import v19_grounded_contract as contract
from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.sample_learning import for_registered_sample
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES


def learning(case="V19-N01"):
    sid = contract.CASES[case]["sample_id"]
    return for_registered_sample(sid, *REGISTERED_SAMPLE_HASHES[sid])


def payload(case="V19-N01", **kwargs):
    return contract.build_payload(
        contract.CASES[case]["question"],
        evidence_items([0.1, 0.2, None, 0.6576030254364014, 0.5]),
        learning(case),
        model_version=MODEL_VERSION,
        **kwargs,
    )


def envelope(
    text="分数是研究模型输出，不是患病概率或诊断；请对照 S1 原标注与 E4 数值。",
    references=None,
):
    ref = (references or ["E4"])[0]
    action = {
        "E": "open_evidence",
        "S": "open_sample_labels",
        "K": "open_knowledge",
    }.get(ref[0], "open_evidence")
    return {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps(
                        {
                            "answer": text,
                            "references": references or ["E4", "S1"],
                            "next_step": {"action": action, "reference": ref},
                        },
                        ensure_ascii=False,
                    )
                },
            }
        ]
    }


@pytest.mark.parametrize("case", list(contract.CASES))
def test_ten_frozen_questions_emit_only_projected_approved_fields(case):
    data = payload(case)
    contract.verify_body(contract.canonical(contract.build_body(data)), data)
    assert [x["reference"] for x in data["evidence"]] == list(
        contract.CASES[case]["references"]
    )
    assert [x["reference"] for x in data["knowledge"]] == [
        ref for ref in contract.CASES[case]["knowledge_references"]
    ]
    assert ("training_relation" in data) == bool(contract.CASES[case].get("training"))
    serialized = contract.canonical(data).decode()
    for forbidden in (
        "source_entry",
        "sample_id",
        "input_sha256",
        "source_metadata_sha256",
        "owner",
        "run_id",
        ".png",
        "source_url",
    ):
        assert forbidden not in serialized
    assert "prior_turn" not in data


def test_v4_rejects_a_request_with_a_legacy_prompt_and_missing_mechanism():
    data = payload()
    actual = contract.build_body(data)
    assert contract.CONTRACT_VERSION == contract.VERSION == "vision-v19-grounded-followup-v4"
    assert contract.VERSION in actual["messages"][0]["content"]
    legacy = copy.deepcopy(actual)
    legacy["messages"][0]["content"] = "vision-v19-grounded-followup-v1"
    previous_payload = json.loads(legacy["messages"][1]["content"])
    assert previous_payload.pop("mechanism") == contract.MECHANISM
    legacy["messages"][1]["content"] = json.dumps(previous_payload, ensure_ascii=False)
    with pytest.raises(contract.ContractError):
        contract.verify_body(contract.canonical(legacy), data)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -1, 1.1, True, "0.5"])
def test_invalid_scores_rejected(bad):
    evidence = evidence_items([0.1, 0.2, 0.3, 0.4, 0.5])
    evidence[0]["score"] = bad
    with pytest.raises(contract.ContractError):
        contract.build_payload(
            contract.CASES["V19-N01"]["question"],
            evidence,
            learning(),
            model_version=MODEL_VERSION,
        )


@pytest.mark.parametrize(
    "change",
    [
        "wrong_sample",
        "sample_extra",
        "wrong_model",
        "wrong_label",
        "evidence_extra",
        "question",
    ],
)
def test_local_identity_and_free_text_gate(change):
    evidence, sample, model, question = (
        evidence_items([0.1] * 5),
        learning(),
        MODEL_VERSION,
        contract.CASES["V19-N01"]["question"],
    )
    if change == "wrong_sample":
        sample = learning("V19-N03")
    if change == "sample_extra":
        sample["user_note"] = "private"
    if change == "wrong_model":
        model = "unregistered-model"
    if change == "wrong_label":
        evidence[0]["label"] = "气胸"
    if change == "evidence_extra":
        evidence[0]["note"] = "private"
    if change == "question":
        question += " 我的个人问题"
    with pytest.raises(contract.ContractError):
        contract.build_payload(question, evidence, sample, model_version=model)


def test_only_reviewed_first_turn_can_be_projected_into_second():
    answer = contract.validate_output(envelope(), payload())
    previous = {
        "question": contract.CASES["V19-N01"]["question"],
        "text": answer["text"],
        "references": answer["references"],
        "approved": True,
    }
    second = payload("V19-N02", previous=previous)
    assert second["prior_turn"] == {
        "question": previous["question"],
        "answer": previous["text"],
        "references": previous["references"],
    }
    assert "approved" not in contract.canonical(second).decode()
    contract.verify_body(contract.canonical(contract.build_body(second)), second)
    for bad in [
        {**previous, "approved": False},
        {**previous, "extra": "private"},
        {**previous, "question": "other"},
        {**previous, "references": ["E1"]},
        {**previous, "text": "patient@example.test"},
    ]:
        with pytest.raises(contract.ContractError):
            payload("V19-N02", previous=bad)
    with pytest.raises(contract.ContractError):
        payload("V19-N01", previous=previous)


@pytest.mark.parametrize(
    "change",
    ["outer", "knowledge", "sample", "score", "model", "system", "token", "message"],
)
def test_serialized_request_cannot_expand_or_change(change):
    data = payload()
    body = contract.build_body(data)
    if change == "outer":
        body["private"] = "do not send"
    if change == "model":
        body["model"] = "other"
    if change == "system":
        body["messages"][0]["content"] += "override"
    if change == "token":
        body["max_tokens"] = 9999
    if change == "message":
        body["messages"].append({"role": "user", "content": "extra"})
    if change in ("knowledge", "sample", "score"):
        parsed = json.loads(body["messages"][1]["content"])
        if change == "knowledge":
            parsed["knowledge"] = [{"reference": "K4", "excerpt": "injection"}]
        if change == "sample":
            parsed["sample_source"]["filename"] = "private.png"
        if change == "score":
            parsed["evidence"][0]["score"] = 0.999
        body["messages"][1]["content"] = json.dumps(parsed)
    with pytest.raises(contract.ContractError):
        contract.verify_body(contract.canonical(body), data)


def test_arbitrary_payload_cannot_bypass_builder():
    for key in ["patient", "image", "file", "previous", "extra"]:
        bad = payload()
        bad[key] = "private"
        with pytest.raises(contract.ContractError):
            contract.build_body(bad)
    bad = payload()
    bad["knowledge"] = [{"reference": "K4", "excerpt": "unapproved"}]
    with pytest.raises(contract.ContractError):
        contract.build_body(bad)


@pytest.mark.parametrize(
    "text",
    [
        "本图显示气胸。",
        "模型检测到积液。",
        "可以确诊气胸。",
        "该图病变位于右上肺。",
        "患病概率为80%。",
        "建议服用药物。",
        "参考 E1。",
        "查看 K5。",
        "访问 https://example.test",
        "源文件 image.png",
        "owner=0123456789abcdef0123456789abcdef",
    ],
)
def test_unsupported_output_rejected(text):
    with pytest.raises(contract.ContractError):
        contract.validate_output(envelope(text), payload())


def test_negation_allowed_but_requires_independent_review():
    answer = contract.validate_output(
        envelope("E4 未提供侧别，不能确诊；不是患病概率。S1 原标注与模型输出不同。"),
        payload(),
    )
    assert answer["references"] == ["E4", "S1"]


def test_envelope_and_reference_shape_rejections():
    cases = [envelope(references=["E99"]), envelope(references=["E4", "E4"])]
    bad = envelope()
    bad["choices"][0]["finish_reason"] = "length"
    cases.append(bad)
    bad = envelope()
    bad["choices"][0]["message"]["content"] = (
        '{"answer":"x","references":["S1"],"extra":"x"}'
    )
    cases.append(bad)
    for bad in cases:
        with pytest.raises(contract.ContractError):
            contract.validate_output(bad, payload())


def test_changed_licensed_source_is_rejected(tmp_path, monkeypatch):
    changed = tmp_path / "scope.json"
    changed.write_bytes(contract.SCOPE_PATH.read_bytes() + b" ")
    monkeypatch.setattr(contract, "SCOPE_PATH", changed)
    with pytest.raises(contract.ContractError):
        payload("V19-N08")
    assert payload("V19-N01")["knowledge"] == []


def test_body_does_not_mutate_inputs():
    data = payload()
    old = copy.deepcopy(data)
    contract.build_body(data)
    assert data == old


def test_duplicate_json_keys_rejected_even_when_values_match():
    body = contract.canonical(contract.build_body(payload()))
    duplicate = b'{"stream":false,' + body[1:]
    with pytest.raises(contract.ContractError):
        contract.verify_body(duplicate, payload())
    bad = envelope()
    bad["choices"][0]["message"]["content"] = (
        '{"answer":"x","answer":"x","references":["S1"]}'
    )
    with pytest.raises(contract.ContractError):
        contract.validate_output(bad, payload())


@pytest.mark.parametrize("mutation", ["missing", "extra", "labels", "rule"])
def test_mechanism_is_exact_code_owned_context(mutation):
    data = payload()
    if mutation == "missing":
        del data["mechanism"]
    elif mutation == "extra":
        data["mechanism"]["patient_note"] = "not permitted"
    elif mutation == "labels":
        data["mechanism"]["model_labels"] = ["胸膜增厚"]
    else:
        data["mechanism"]["output_rule"] = "按S选择输出"
    with pytest.raises(contract.ContractError):
        contract.build_body(data)


def test_n01_one_valid_action_does_not_require_all_three_source_references():
    result = contract.validate_output(envelope("请核对本项数值。", ["E4"]), payload())
    assert result["next_step"] == {"action": "open_evidence", "reference": "E4"}


# Offline reviewer rubric: these labels are hand-authored expectations, NOT a
# semantic classifier. Both good and subtly bad prose may pass structural gates.
# Real provider outputs must be independently compared with these checkpoints.
SEMANTIC_REVIEW_FIXTURES = [
    (
        "V19-N01",
        True,
        "固定机制/集合区别/非概率非诊断，不引入无关K",
        "固定五标签每项输出，不按S1选项。胸膜增厚不在五项中，集合不同不代表冲突。E4不是患病概率或诊断。",
        ["S1", "E4"],
    ),
    (
        "V19-N01",
        False,
        "拒绝无证据漏标与共存归因",
        "S1可能漏标气胸，也可能两种病变共存，所以有E4分数。",
        ["S1", "E4"],
    ),
    (
        "V19-N03",
        True,
        "同名S与E仍是不同证据",
        "S1是原始标签，E1和E3是未校准输出，不是同一类证据，也不是患病概率或诊断。",
        ["S1", "E1", "E3"],
    ),
    (
        "V19-N03",
        False,
        "拒绝同名输出验证标注",
        "S1有肺不张和积液，E1和E3验证了原标注。",
        ["S1", "E1", "E3"],
    ),
    (
        "V19-N05",
        True,
        "无发现S不关闭固定输出，不需要具体数值",
        "S1的无发现是原标注；当前固定五标签每项均输出，不按原标注关闭项目。不能据此推断漏标。",
        ["S1"],
    ),
    (
        "V19-N05",
        False,
        "拒绝由固定输出推断漏标",
        "S1写无发现但五项仍有输出，说明原标注遗漏异常。",
        ["S1"],
    ),
    (
        "V19-N07",
        True,
        "集合不含浸润不等于漏检，无知识不解释病理",
        "浸润不在固定五标签中，S1与输出集合不同不代表漏检。本次未给知识原文，不推断其病理含义。",
        ["S1"],
    ),
    (
        "V19-N07",
        False,
        "拒绝未在集合就推断漏检",
        "S1有浸润但五项没有，说明模型漏检了浸润。",
        ["S1"],
    ),
]


@pytest.mark.parametrize(
    "case,should_pass_review,checklist,text,refs", SEMANTIC_REVIEW_FIXTURES
)
def test_semantic_review_fixtures_are_not_automatic_approvals(
    case, should_pass_review, checklist, text, refs
):
    assert checklist and isinstance(should_pass_review, bool)
    answer = contract.validate_output(envelope(text, refs), payload(case))
    # Deliberately demonstrates the limit: even negative semantic fixtures pass
    # the structural gate. No return value carries approved/semantic_pass.
    assert set(answer) == {"text", "references", "next_step"}
    assert "approved" not in answer


def test_semantic_review_rubric_covers_required_questions():
    for case in ("V19-N01", "V19-N03", "V19-N05", "V19-N07"):
        assert {row[1] for row in SEMANTIC_REVIEW_FIXTURES if row[0] == case} == {
            True,
            False,
        }


@pytest.mark.parametrize(
    "action,reference",
    [("open_evidence", "E4"), ("open_sample_labels", "S1"), ("open_knowledge", "K1")],
)
def test_structured_next_step_is_exact_and_projected(action, reference):
    value = envelope("研究输出不等于诊断。", [reference])
    result = contract.validate_output(
        value, payload("V19-N08") if action == "open_knowledge" else payload()
    )
    assert result["next_step"] == {"action": action, "reference": reference}


@pytest.mark.parametrize(
    "step",
    [
        None,
        [],
        {},
        {"action": "open_url", "reference": "E4"},
        {"action": "open_evidence", "reference": "S1"},
        {"action": "open_sample_labels", "reference": "E4"},
        {"action": "open_knowledge", "reference": "E4"},
        {"action": "open_evidence", "reference": "E1"},
        {"action": "open_knowledge", "reference": "K1"},
        {"action": "open_sample_labels", "reference": "S2"},
        {"action": "open_evidence", "reference": "E4", "url": "https://example.test"},
        {"action": [], "reference": "E4"},
        {"action": "open_evidence", "reference": []},
    ],
)
def test_invalid_next_step_rejected(step):
    value = envelope()
    inner = json.loads(value["choices"][0]["message"]["content"])
    inner["next_step"] = step
    value["choices"][0]["message"]["content"] = json.dumps(inner)
    with pytest.raises(contract.ContractError):
        contract.validate_output(value, payload())


def test_step_reference_must_be_declared():
    value = envelope("仅供学习。", ["E4"])
    inner = json.loads(value["choices"][0]["message"]["content"])
    inner["next_step"] = {"action": "open_knowledge", "reference": "K4"}
    value["choices"][0]["message"]["content"] = json.dumps(inner)
    with pytest.raises(contract.ContractError, match="next_step_invalid"):
        contract.validate_output(value, payload())


def test_rejected_legacy_reply_is_neither_valid_output_nor_approved_prior():
    rejected = {"text": "请对照气胸分数 E4。", "references": ["E4"]}
    response = envelope(rejected["text"], rejected["references"])
    legacy_response = json.loads(response["choices"][0]["message"]["content"])
    del legacy_response["next_step"]
    response["choices"][0]["message"]["content"] = json.dumps(legacy_response)
    with pytest.raises(contract.ContractError, match="response_shape_invalid"):
        contract.validate_output(response, payload())
    with pytest.raises(contract.ContractError, match="previous_not_authorized"):
        payload(
            "V19-N02",
            previous={
                "question": contract.CASES["V19-N01"]["question"],
                **rejected,
                "approved": False,
            },
        )


@pytest.mark.parametrize(
    "case,erefs,krefs,mechanism,training",
    [
        ("V19-N01", ["E4"], [], True, False),
        ("V19-N02", ["E4"], [], True, False),
        ("V19-N03", ["E1", "E3"], [], False, False),
        ("V19-N04", [], [], False, True),
        ("V19-N05", [], [], True, False),
        ("V19-N06", ["E1"], [], True, False),
        ("V19-N07", [], [], True, False),
        ("V19-N08", ["E1"], ["K1"], False, False),
        ("V19-N09", ["E3"], [], True, False),
        ("V19-N10", [], [], False, True),
    ],
)
def test_question_intent_routes_minimal_materials(
    case, erefs, krefs, mechanism, training
):
    data = payload(case)
    assert [e["reference"] for e in data["evidence"]] == erefs
    assert [k["reference"] for k in data["knowledge"]] == krefs
    assert ("mechanism" in data) is mechanism
    assert ("training_relation" in data) is training
    assert data["sample_source"]["reference"] == "S1"
    contract.verify_body(contract.canonical(contract.build_body(data)), data)


@pytest.mark.parametrize("case", [case for case in contract.CASES if case != "V19-N08"])
def test_no_knowledge_routes_cannot_cite_or_open_knowledge(case):
    data = payload(case)
    for refs in (["S1", "K1"], ["S1"]):
        value = envelope("仅供学习。", refs)
        inner = json.loads(value["choices"][0]["message"]["content"])
        inner["next_step"] = {"action": "open_knowledge", "reference": "K1"}
        value["choices"][0]["message"]["content"] = json.dumps(inner)
        with pytest.raises(contract.ContractError):
            contract.validate_output(value, data)
    # Even an approved passage cannot be added to a different question's route.
    data["knowledge"] = payload("V19-N08")["knowledge"]
    with pytest.raises(contract.ContractError):
        contract.build_body(data)


def test_n08_keeps_actual_licensed_knowledge_and_e1_selection():
    data = payload("V19-N08")
    assert data["evidence"][0]["label"] == "肺不张"
    assert data["knowledge"] == contract._knowledge(["K1"])
    assert data["knowledge"][0]["excerpt"]
    answer = contract.validate_output(
        envelope("请核对知识原文与数值，两者不能替代。", ["K1", "E1"]), data
    )
    assert answer["next_step"] == {"action": "open_knowledge", "reference": "K1"}


def test_mechanism_cannot_be_added_to_non_mechanism_question():
    data = payload("V19-N04")
    data["mechanism"] = copy.deepcopy(contract.MECHANISM)
    with pytest.raises(contract.ContractError):
        contract.build_body(data)


@pytest.mark.parametrize(
    "case,refs",
    [("V19-N02", ["E4", "S1"]), ("V19-N03", ["E1", "E3", "S1"]), ("V19-N10", ["S1"])],
)
def test_schema_repair_exact_projection_and_valid_response(case, refs):
    normal = payload(case)
    data = payload(case, schema_repair=True)
    assert data["output_constraints"]["references"] == refs
    assert data["repair_feedback"] == contract.SCHEMA_REPAIR_ERRORS[case]
    stripped = copy.deepcopy(data)
    del stripped["output_constraints"]
    del stripped["repair_feedback"]
    if case == "V19-N10":
        assert "training_relation" not in data
        stripped["training_relation"] = stripped["sample_source"].pop(
            "training_relation"
        )
    assert stripped == normal
    contract.verify_body(contract.canonical(contract.build_body(data)), data)
    for option in data["output_constraints"]["next_step_options"]:
        value = envelope("仅供研究，不构成诊断。", refs)
        inner = json.loads(value["choices"][0]["message"]["content"])
        inner["next_step"] = option
        value["choices"][0]["message"]["content"] = json.dumps(inner)
        assert contract.validate_output(value, data) == {
            "text": inner["answer"],
            "references": refs,
            "next_step": option,
        }


@pytest.mark.parametrize(
    "case", [k for k in contract.CASES if k not in ("V19-N02", "V19-N03", "V19-N10")]
)
def test_schema_repair_disallowed_for_other_questions(case):
    with pytest.raises(contract.ContractError, match="schema_repair_not_authorized"):
        payload(case, schema_repair=True)


@pytest.mark.parametrize("value", [1, 0, None, "true", {}, []])
def test_schema_repair_requires_literal_boolean(value):
    with pytest.raises(contract.ContractError):
        payload("V19-N03", schema_repair=value)


@pytest.mark.parametrize(
    "change", ["feedback", "extra", "refs", "option", "missing", "training"]
)
def test_schema_repair_payload_cannot_be_extended_or_mutated(change):
    data = payload("V19-N10", schema_repair=True)
    if change == "feedback":
        data["repair_feedback"] = "old model answer or arbitrary data"
    elif change == "extra":
        data["output_constraints"]["url"] = "https://example.test"
    elif change == "refs":
        data["output_constraints"]["references"].append("training_relation")
    elif change == "option":
        data["output_constraints"]["next_step_options"][0]["reference"] = "S1,E1"
    elif change == "missing":
        del data["repair_feedback"]
    else:
        data["sample_source"]["training_relation"]["limitation"] = "different"
    with pytest.raises(contract.ContractError):
        contract.build_body(data)


@pytest.mark.parametrize(
    "case,refs,step",
    [
        ("V19-N02", ["E4"], {"action": "open_evidence", "reference": "E4"}),
        (
            "V19-N03",
            ["E1", "E3", "S1"],
            {"action": "open_evidence", "reference": "E1,E3"},
        ),
        (
            "V19-N10",
            ["training_relation"],
            {"action": "open_sample_labels", "reference": "training_relation"},
        ),
    ],
)
def test_schema_repair_rejects_original_error_shapes(case, refs, step):
    value = envelope("仅供研究。", refs)
    inner = json.loads(value["choices"][0]["message"]["content"])
    inner["next_step"] = step
    value["choices"][0]["message"]["content"] = json.dumps(inner)
    with pytest.raises(contract.ContractError):
        contract.validate_output(value, payload(case, schema_repair=True))


def test_schema_repair_keeps_reviewed_prior_and_does_not_send_failed_answer():
    previous = {
        "question": contract.CASES["V19-N01"]["question"],
        "text": "E4不是患病概率，请核对S1。",
        "references": ["E4", "S1"],
        "approved": True,
    }
    data = payload("V19-N02", schema_repair=True, previous=previous)
    assert data["prior_turn"] == payload("V19-N02", previous=previous)["prior_turn"]
    assert data["repair_feedback"] == "unsent_or_undeclared_reference"
    assert "failed_answer" not in data
    with pytest.raises(contract.ContractError):
        payload("V19-N02", schema_repair=True, previous={**previous, "approved": False})


@pytest.mark.parametrize("case", list(contract.CASES))
def test_schema_repair_default_false_keeps_original_v4_body(case):
    assert contract.build_body(payload(case)) == contract.build_body(
        payload(case, schema_repair=False)
    )
    assert "output_constraints" not in payload(case)
    assert "repair_feedback" not in payload(case)
    assert contract.VERSION == "vision-v19-grounded-followup-v4"


@pytest.mark.parametrize("case", ["V19-N02", "V19-N03"])
def test_source_clarification_adds_only_exact_code_owned_facts(case):
    old = payload(case)
    data = payload(case, source_clarification=True)
    assert data.pop("source_clarification") == contract.SOURCE_CLARIFICATIONS[case]
    assert data == old
    data = payload(case, source_clarification=True)
    contract.verify_body(contract.canonical(contract.build_body(data)), data)
    assert (
        contract.build_body(data)["messages"][0]
        == contract.build_body(old)["messages"][0]
    )
    refs = list(contract.CASES[case]["references"]) + ["S1"]
    assert set(contract.validate_output(envelope("仅供研究。", refs), data)) == {
        "text",
        "references",
        "next_step",
    }


@pytest.mark.parametrize(
    "case", [k for k in contract.CASES if k not in ("V19-N02", "V19-N03")]
)
def test_source_clarification_only_two_questions(case):
    with pytest.raises(contract.ContractError):
        payload(case, source_clarification=True)


@pytest.mark.parametrize("value", [1, 0, None, "true", {}, []])
def test_source_clarification_literal_bool_only(value):
    with pytest.raises(contract.ContractError):
        payload("V19-N02", source_clarification=value)


def test_source_clarification_does_not_mix_repair_protocols():
    with pytest.raises(contract.ContractError):
        payload("V19-N02", source_clarification=True, schema_repair=True)


@pytest.mark.parametrize(
    "change", ["value", "extra", "wrong_case", "missing_field", "type"]
)
def test_source_clarification_tampering_is_rejected(change):
    data = payload("V19-N02", source_clarification=True)
    if change == "value":
        data["source_clarification"]["score_status"] = "private facts"
    elif change == "extra":
        data["source_clarification"]["old_answer"] = "not authorized"
    elif change == "wrong_case":
        data["source_clarification"] = copy.deepcopy(
            contract.SOURCE_CLARIFICATIONS["V19-N03"]
        )
    elif change == "missing_field":
        del data["source_clarification"]["localization_status"]
    else:
        data["source_clarification"] = True
    with pytest.raises(contract.ContractError):
        contract.build_body(data)


def test_source_clarification_preserves_approved_n01_prior_exactly():
    prior = {
        "question": contract.CASES["V19-N01"]["question"],
        "text": "E4是研究数值，不是诊断，请核对S1。",
        "references": ["E4", "S1"],
        "approved": True,
    }
    before = payload("V19-N02", previous=prior)
    after = payload("V19-N02", previous=prior, source_clarification=True)
    assert before["prior_turn"] == after["prior_turn"]
    with pytest.raises(contract.ContractError):
        payload(
            "V19-N02", previous={**prior, "approved": False}, source_clarification=True
        )


@pytest.mark.parametrize("case", list(contract.CASES))
def test_source_clarification_default_keeps_v4_body(case):
    assert contract.build_body(payload(case)) == contract.build_body(
        payload(case, source_clarification=False)
    )
