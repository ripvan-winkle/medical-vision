import json

from v19_fixtures import synthetic_payload

from medical_vision_api.v19_private_diagnostics import retain_grounded_response

KEY = "SYNTHETIC_TOKEN_VALUE_12345"


def payload():
    return synthetic_payload("V19-N02")


def result():
    return {
        "answer": "E4的气胸分数是未校准研究数值，不是患病概率或诊断。",
        "references": ["E4"],
        "next_step": {"action": "open_evidence", "reference": "E4"},
    }


def raw(value):
    return json.dumps(
        {
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(value)}}
            ]
        }
    ).encode()


def test_mock_answer_retained_pending_not_published():
    answer = result()
    kept = retain_grounded_response(raw(answer), payload(), api_key=KEY)
    assert kept["status"] == "safe_pending_independent_review"
    assert kept["response"] == answer and not kept["publishable"]
    assert kept["semantic_review_required"] and "raw_base64" not in kept


def test_safe_content_failure_and_extra_fields_do_not_discard_answer():
    answer = result()
    answer["references"] = ["E999"]
    kept = retain_grounded_response(raw(answer), payload(), api_key=KEY)
    assert kept["status"] == "safe_rejected_review_only"
    assert kept["response"] == answer and not kept["publishable"]
    answer = result()
    answer["unused"] = "not retained extra"
    kept = retain_grounded_response(raw(answer), payload(), api_key=KEY)
    assert kept["reason"] == "response_shape_invalid"
    assert "unused" not in kept["response"] and kept["omitted_extra_fields"] == 1
    assert kept["response"]["answer"] == answer["answer"]


def test_all_retained_string_fields_secret_checked_even_invalid_refs():
    for field in ("answer", "references", "action", "reference"):
        answer = result()
        if field == "answer":
            answer[field] = KEY
        elif field == "references":
            answer[field] = [KEY]
        else:
            answer["next_step"][field] = KEY
        denied = retain_grounded_response(raw(answer), payload(), api_key=KEY)
        assert denied["status"] == "not_retained" and "response" not in denied
        assert KEY not in json.dumps(denied)


def test_escaped_secret_duplicate_json_and_encoding_limits_reject():
    answer = result()
    answer["answer"] = KEY
    encoded = (
        raw(answer)
        .decode()
        .replace(KEY, "".join(f"\\u{ord(c):04x}" for c in KEY))
        .encode()
    )
    assert "response" not in retain_grounded_response(encoded, payload(), api_key=KEY)
    for encoded in (b'{"choices":[],"choices":[]}', b"\xff", b" " * 65537):
        assert "response" not in retain_grounded_response(
            encoded, payload(), api_key=KEY
        )
    answer["answer"] = "text\ud800"
    assert "response" not in retain_grounded_response(
        raw(answer), payload(), api_key=KEY
    )


def test_identifier_and_unbounded_strings_never_retained():
    for text in ("a@example.com", "ａ＠example.com", "x" * 4001):
        answer = result()
        answer["answer"] = text
        assert "response" not in retain_grounded_response(
            raw(answer), payload(), api_key=KEY
        )
