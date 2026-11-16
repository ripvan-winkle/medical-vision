import json

import httpx
import pytest

from medical_vision_api.explainer import (
    SCORE_MISSING_TEXT,
    SCORE_PRESENT_TEXT,
    ExplainerConfig,
    ExplainerError,
    explain,
)
from medical_vision_api.run_contract import evidence_items


def test_only_allowlisted_evidence_and_one_mock_request():
    seen = []

    def transport(req):
        seen.append(req)
        body = json.loads(req.content)
        items = json.loads(body["messages"][1]["content"])["evidence"]
        response = {"items": [{**i, "text": "合成测试"} for i in items]}
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(response, ensure_ascii=False)
                        },
                    }
                ]
            },
        )

    items = evidence_items([0.1234567, None, 0.3, 0.4, 0.5])
    items[0]["path"] = "/private/secret.png"
    items[0]["patient"] = "hidden"
    config = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "mock-model",
        "mock-key",
    )
    result = explain(
        config, items, transport=httpx.MockTransport(transport), authorized=True
    )
    assert len(seen) == 1 and len(result) == 5
    req = seen[0]
    assert req.url.path == "/compatible-mode/v1/chat/completions"
    body = json.loads(req.content)
    assert body["max_tokens"] == 512 and body["model"] == "mock-model"
    sent = json.loads(body["messages"][1]["content"])
    assert set(sent) == {"evidence"}
    assert all(set(x) == {"reference", "label", "score"} for x in sent["evidence"])
    assert b"private" not in req.content and b"hidden" not in req.content


def test_redirect_timeout_invalid_endpoint_and_explicit_authorization():
    items = evidence_items([None] * 5)
    cfg = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "model",
        "key",
    )
    requests = []

    def redirect(req):
        requests.append(req)
        return httpx.Response(302, headers={"location": "https://untrusted.example/"})

    with pytest.raises(ExplainerError):
        explain(cfg, items, transport=httpx.MockTransport(redirect), authorized=True)
    assert len(requests) == 1

    def timeout(req):
        raise httpx.ReadTimeout("test")

    with pytest.raises(ExplainerError):
        explain(cfg, items, transport=httpx.MockTransport(timeout), authorized=True)
    with pytest.raises(ExplainerError):
        explain(cfg, items, transport=httpx.MockTransport(redirect), authorized=False)
    with pytest.raises(ExplainerError):
        explain(
            ExplainerConfig(
                "http://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
                "model",
                "key",
            ),
            items,
            transport=httpx.MockTransport(redirect),
            authorized=True,
        )


@pytest.mark.parametrize(
    "model, expected",
    [("qwen3.8-flash", False), ("qwen3.8-plus", None), ("qwen3.8-flash-variant", None)],
)
def test_thinking_disabled_only_for_configured_qwen_flash(model, expected):
    sent = []

    def mock(request):
        payload = json.loads(request.content)
        sent.append(payload)
        items = json.loads(payload["messages"][1]["content"])["evidence"]
        content = json.dumps(
            {"items": [{**item, "text": "模拟解释"} for item in items]},
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": content}}]
            },
        )

    config = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        model,
        "fake-key",
    )
    explain(
        config,
        evidence_items([0.1, None, 0.3, 0.4, 0.5]),
        authorized=True,
        transport=httpx.MockTransport(mock),
    )
    assert len(sent) == 1
    assert sent[0]["stream"] is False and sent[0]["max_tokens"] == 512
    if expected is None:
        assert "enable_thinking" not in sent[0]
    else:
        assert sent[0]["enable_thinking"] is False


@pytest.mark.parametrize(
    "content, expected",
    [
        ("```json\n{}\n```", "content_json"),
        ("[]", "content_structure"),
        ('{"items":{}}', "content_structure"),
        ('{"items":[]}', "items_count"),
        ('{"items":[{}, {}, {}, {}, {}]}', "item_shape"),
    ],
)
def test_malformed_response_is_rejected_with_content_free_category(content, expected):
    def mock(request):
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": content}}]
            },
        )

    cfg = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "qwen3.8-flash",
        "fake-key",
    )
    with pytest.raises(ExplainerError) as error:
        explain(
            cfg,
            evidence_items([0.1] * 5),
            authorized=True,
            transport=httpx.MockTransport(mock),
        )
    assert str(error.value) == expected
    assert content not in str(error.value)


def test_qwen_json_mode_and_prompt_contract_do_not_change_other_models():
    bodies = []

    def mock(request):
        body = json.loads(request.content)
        bodies.append(body)
        items = json.loads(body["messages"][1]["content"])["evidence"]
        content = json.dumps(
            {"items": [{**item, "text": "合成解释"} for item in items]},
            ensure_ascii=False,
        )
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": content}}]
            },
        )

    for model in ("qwen3.8-flash", "another-model"):
        explain(
            ExplainerConfig(
                "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
                model,
                "fake-key",
            ),
            evidence_items([0.1] * 5),
            authorized=True,
            transport=httpx.MockTransport(mock),
        )
    assert bodies[0]["response_format"] == {"type": "json_object"}
    assert "JSON" in bodies[0]["messages"][0]["content"]
    assert "response_format" not in bodies[1]


def test_strict_external_text_contract_accepts_present_and_missing_scores():
    def mock(request):
        body = json.loads(request.content)
        assert SCORE_PRESENT_TEXT in body["messages"][0]["content"]
        assert SCORE_MISSING_TEXT in body["messages"][0]["content"]
        items = json.loads(body["messages"][1]["content"])["evidence"]
        for item in items:
            item["text"] = (
                SCORE_MISSING_TEXT if item["score"] is None else SCORE_PRESENT_TEXT
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps({"items": items}, ensure_ascii=False)
                        },
                    }
                ]
            },
        )

    items = evidence_items([0.1, None, 0.3, 0.4, 0.5])
    output = explain(
        ExplainerConfig(
            "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
            "qwen3.8-flash",
            "fake",
        ),
        items,
        authorized=True,
        transport=httpx.MockTransport(mock),
        strict_text=True,
    )
    assert [item["score"] for item in output] == [0.1, None, 0.3, 0.4, 0.5]
    assert output[1]["text"] == SCORE_MISSING_TEXT


@pytest.mark.parametrize(
    "unsafe",
    [
        "证据显示存在肺不张迹象",
        "证据强烈支持气胸可能性",
        "未见病变",
        "不能排除疾病",
        "病情严重",
        "患病概率较高",
        "左肺发现异常",
        SCORE_PRESENT_TEXT + "存在异常。",
    ],
)
def test_strict_external_text_rejects_unapproved_claims_without_exposing_them(unsafe):
    items = evidence_items([0.1, None, 0.3, 0.4, 0.5])
    output = [
        {
            **item,
            "text": SCORE_MISSING_TEXT if item["score"] is None else SCORE_PRESENT_TEXT,
        }
        for item in items
    ]
    output[0]["text"] = unsafe
    response = httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps({"items": output}, ensure_ascii=False)
                    },
                }
            ]
        },
    )
    with pytest.raises(ExplainerError, match="^content_unsafe$") as error:
        explain(
            ExplainerConfig(
                "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
                "qwen3.8-flash",
                "fake",
            ),
            items,
            authorized=True,
            transport=httpx.MockTransport(lambda _: response),
            strict_text=True,
        )
    assert unsafe not in str(error.value)


@pytest.mark.parametrize("change", ["reference", "label", "score", "order"])
def test_strict_external_rejects_reference_label_score_or_order_mismatch(change):
    items = evidence_items([0.1, None, 0.3, 0.4, 0.5])
    output = [
        {
            **item,
            "text": SCORE_MISSING_TEXT if item["score"] is None else SCORE_PRESENT_TEXT,
        }
        for item in items
    ]
    if change == "reference":
        output[0]["reference"] = "E1 存在病变"
    elif change == "label":
        output[0]["label"] = "已发现肺不张"
    elif change == "score":
        output[0]["score"] = 0.9
    else:
        output[0], output[2] = output[2], output[0]
    response = httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps({"items": output}, ensure_ascii=False)
                    },
                }
            ]
        },
    )
    with pytest.raises(ExplainerError, match="^content_mismatch$"):
        explain(
            ExplainerConfig(
                "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
                "qwen3.8-flash",
                "fake",
            ),
            items,
            authorized=True,
            transport=httpx.MockTransport(lambda _: response),
            strict_text=True,
        )


@pytest.mark.parametrize(
    "response, expected",
    [
        (httpx.Response(200, content=b"not-json-private"), "provider_json"),
        (httpx.Response(200, json={"choices": []}), "provider_envelope"),
        (
            httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "length", "message": {"content": "private"}}
                    ]
                },
            ),
            "incomplete_output",
        ),
        (
            httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "stop", "message": {"content": None}}]
                },
            ),
            "provider_envelope",
        ),
    ],
)
def test_response_envelope_diagnostics_never_expose_content(response, expected):
    cfg = ExplainerConfig(
        "https://example.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
        "qwen3.8-flash",
        "fake-key",
    )
    with pytest.raises(ExplainerError) as error:
        explain(
            cfg,
            evidence_items([0.1] * 5),
            authorized=True,
            transport=httpx.MockTransport(lambda _: response),
        )
    assert str(error.value) == expected
    assert "private" not in str(error.value)
