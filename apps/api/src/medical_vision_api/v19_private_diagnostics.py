"""Private invalid-response evidence. Never exposed by product read endpoints."""

import base64
import hashlib
import json
import re

LIMIT = 65536
VALIDATION_CODES = frozenset(
    {
        "response_json_invalid",
        "duplicate_json_field",
        "response_shape_invalid",
        "answer_shape_invalid",
        "answer_references_invalid",
        "unsent_or_undeclared_reference",
        "unsupported_clinical_claim",
        "unrequested_identifier",
        "invalid_response",
        "next_step_invalid",
    }
)
SECRET_KEYS = re.compile(
    r"(?:authorization|api.?key|access.?token|refresh.?token|password|secret|cookie|credential)",
    re.IGNORECASE,
)
SECRET_TEXT = re.compile(
    r'(?:\bBearer\s+\S+|\bsk-[A-Za-z0-9_-]{8,}|(?:api[_-]?key|password|secret|access[_-]?token)\s*[=:]\s*["\']?\S+)',
    re.IGNORECASE,
)


class DuplicateFieldError(ValueError):
    pass


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateFieldError("duplicate field")
        result[key] = value
    return result


def capture(raw, code, *, api_key=None):
    """Hash original bytes; retain bounded raw only when no secret indicators exist."""
    result = {
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "response_bytes": len(raw),
        "validation_code": code if code in VALIDATION_CODES else "invalid_response",
        "retention": "metadata_only",
        "raw_base64": None,
    }
    if len(raw) > LIMIT:
        result["retention"] = "oversize_rejected"
        return result
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeError:
        result["retention"] = "unsafe_encoding_rejected"
        return result
    budget = [LIMIT * 4, 4096]

    def inspect(value, depth=0):
        budget[1] -= 1
        if depth > 12 or budget[1] < 0:
            return "inspection_limit_rejected"
        if isinstance(value, dict):
            for k, v in value.items():
                for item in (k, v):
                    reason = inspect(item, depth + 1)
                    if reason:
                        return reason
        elif isinstance(value, list):
            for item in value:
                reason = inspect(item, depth + 1)
                if reason:
                    return reason
        elif isinstance(value, str):
            budget[0] -= len(value)
            if budget[0] < 0:
                return "inspection_limit_rejected"
            if (
                SECRET_KEYS.search(value)
                or SECRET_TEXT.search(value)
                or (api_key and api_key in value)
            ):
                return "secret_indicator_rejected"
            # Inspect decoded JSON strings too, including JSON embedded in content.
            try:
                nested = json.loads(value, object_pairs_hook=unique_pairs)
            except DuplicateFieldError:
                return "duplicate_field_rejected"
            except RecursionError:
                return "inspection_limit_rejected"
            except ValueError:
                # Escaped text that cannot be safely interpreted is not retained.
                return (
                    "unsafe_encoding_rejected"
                    if "\\u" in value or "\\x" in value
                    else None
                )
            return inspect(nested, depth + 1)
        return None

    reason = inspect(text)
    if reason:
        result["retention"] = reason
        return result
    result.update(
        retention="private_bounded_raw",
        raw_base64=base64.b64encode(raw).decode("ascii"),
    )
    return result


def retain_grounded_response(raw, payload, *, api_key, v27=False):
    """Private v4 three-field review only; no raw envelope or automatic approval."""
    from .v19_grounded_contract import ContractError, validate_output

    record = {
        "envelope_sha256": hashlib.sha256(raw).hexdigest(),
        "envelope_bytes": len(raw),
        "status": "not_retained",
        "semantic_review_required": True,
        "publishable": False,
    }
    if not api_key or len(raw) > LIMIT:
        return {**record, "reason": "scan_key_or_size_invalid"}
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
        stack = [(envelope, 0)]
        nodes = 0
        while stack:
            value, depth = stack.pop()
            nodes += 1
            if depth > 12 or nodes > 4096:
                return {**record, "reason": "envelope_structure_limit"}
            if isinstance(value, dict):
                stack.extend((v, depth + 1) for pair in value.items() for v in pair)
            elif isinstance(value, list):
                stack.extend((v, depth + 1) for v in value)
        content = envelope["choices"][0]["message"]["content"]
        if not isinstance(content, str) or len(content) > 16384:
            return {**record, "reason": "content_shape_invalid"}
        parsed = json.loads(content, object_pairs_hook=unique_pairs)
        if (
            not isinstance(parsed, dict)
            or not isinstance(parsed.get("answer"), str)
            or not 1 <= len(parsed["answer"]) <= 4000
        ):
            return {**record, "reason": "answer_unavailable_or_unbounded"}
        projected = {"answer": parsed["answer"]}
        strings = [parsed["answer"]]
        if "references" in parsed:
            refs = parsed["references"]
            if (
                not isinstance(refs, list)
                or len(refs) > 32
                or any(not isinstance(v, str) or len(v) > 128 for v in refs)
            ):
                return {**record, "reason": "references_unbounded"}
            projected["references"] = refs
            strings.extend(refs)
        if "next_step" in parsed:
            step = parsed["next_step"]
            if (
                not isinstance(step, dict)
                or not set(step) <= {"action", "reference"}
                or any(not isinstance(v, str) or len(v) > 128 for v in step.values())
            ):
                return {**record, "reason": "action_unbounded"}
            projected["next_step"] = step
            strings.extend(step.values())
        for value in strings:
            encoded = value.encode("utf-8")
            # Existing identifier patterns plus the recursive credential scanner.
            import unicodedata

            normalized = unicodedata.normalize("NFKC", value)
            if re.search(
                r"https?://|[\w.+-]+@[\w.-]+|\b[0-9a-f]{32,}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\S+\.(?:png|jpe?g|dcm)\b",
                normalized,
                re.IGNORECASE,
            ):
                return {**record, "reason": "unrequested_identifier"}
            if (
                capture(encoded, "invalid_response", api_key=api_key)["retention"]
                != "private_bounded_raw"
            ):
                return {**record, "reason": "private_field_unsafe"}
    except (ValueError, TypeError, KeyError, IndexError, RecursionError, UnicodeError):
        return {**record, "reason": "private_parse_or_encoding_invalid"}
    code = None
    try:
        answer = validate_output(envelope, payload, v27=True) if v27 else validate_output(envelope, payload)
        if v27:
            from .v19_grounded_contract import case_for_question
            from .v27_answer_guidance import reply_violation

            code = reply_violation(case_for_question(payload["question"]), answer, payload)
    except ContractError as exc:
        candidate = exc.args[0] if len(exc.args) == 1 else None
        codes = VALIDATION_CODES | {
            "repair_references_mismatch",
            "payload_not_authorized",
            "serialized_payload_not_authorized",
        }
        code = (
            candidate
            if isinstance(candidate, str) and candidate in codes
            else "invalid_response"
        )
    except (ValueError, TypeError, KeyError, IndexError, RecursionError, UnicodeError):
        code = "invalid_response"
    return {
        **record,
        "status": "safe_rejected_review_only"
        if code
        else "safe_pending_independent_review",
        "reason": code,
        "content_validation_passed": code is None,
        "response": projected,
        "omitted_extra_fields": len(
            set(parsed) - {"answer", "references", "next_step"}
        ),
    }
