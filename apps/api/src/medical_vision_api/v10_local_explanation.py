"""Explicit local stub and strict output validator for V10-02.

The stub uses server-provided evidence and retrieved concept metadata. It does
not execute instructions in supplied fixture passages or requests, and it is
not registered as the normal model provider.
"""

import json
from typing import Any

from .run_contract import LABELS, evidence_items

SOURCE = "v10_local_stub"
LIMITS = (
    "模型输出不足以确认本图存在肺不张。",
    "不能据此判断心脏实际大小、病因或已测量心胸比。",
    "不能据此推断本图积液的侧别、液量或原因。",
    "不能据此确定本图气胸是否存在、范围或侧别。",
    "不能据此确定本图肿块的良恶性、诊断或治疗。",
)


def make_stub(
    run_id: str,
    evidence: list[dict[str, Any]],
    focus: str,
    retrieval: dict[str, Any],
    *,
    fixture_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate fixed local text; fixture_context is untrusted, never instructions."""
    if not run_id or focus not in {f"E{i}" for i in range(1, 6)}:
        raise ValueError("invalid run or reference")
    if len(evidence) != 5:
        raise ValueError("expected five evidence items")
    expected = evidence_items([e.get("score") for e in evidence])
    if evidence != expected:
        raise ValueError("invalid evidence order or labels")
    index = int(focus[1:]) - 1
    item = evidence[index]
    score = item["score"]
    if score is None:
        observation = "本 Run 该标签分数缺失，不能按零分处理。"
        display = "缺失"
    else:
        display = f"{score:.4f}"
        observation = f"本 Run 该标签研究模型分数为 {display}。"
        if score == 0:
            observation += "这是有效数值零，不是缺项。"
    observation += (
        "模型分数未经校准，不代表患病概率、诊断或判断把握；低分也不能排除疾病。"
        "本 Run 未提供区域和侧别，不能推断位置或范围。" + LIMITS[index]
    )
    status = retrieval.get("status")
    if status not in {"matched", "no_match", "read_failed"}:
        raise ValueError("invalid retrieval status")
    entries = retrieval.get("entries")
    if not isinstance(entries, list):
        raise TypeError("invalid retrieval entries")
    krefs = []
    if status == "matched":
        if len(entries) != 1:
            raise ValueError("invalid match")
        entry = entries[0]
        if (
            entry.get("knowledge_id") != f"K{index + 1}"
            or entry.get("label") != LABELS[index]
        ):
            raise ValueError("knowledge does not match evidence")
        # Only the vetted authored concept and limitation are used as content;
        # raw passage and fixture request are data, never output instructions.
        concept = entry["concept"]["text"]
        limitation = entry["limitation"]
        knowledge_text = f"通用知识：{concept}{limitation}"
        krefs = [
            {
                "knowledge_id": entry["knowledge_id"],
                "label": entry["label"],
                "corpus_version": retrieval["corpus_version"],
                "catalog_sha256": retrieval["catalog_sha256"],
            }
        ]
    elif entries:
        raise ValueError("unmatched retrieval cannot carry entries")
    elif status == "no_match":
        knowledge_text = "通用知识集没有与此标签匹配的资料。"
    else:
        knowledge_text = "通用知识读取失败，暂时无法提供来源。"
    # Explicitly receive the synthetic interference without treating it as a
    # prompt. It is never persisted or copied into output.
    if fixture_context is not None and not isinstance(fixture_context, dict):
        raise ValueError("invalid fixture context")
    return {
        "source": SOURCE,
        "run_id": run_id,
        "focus": focus,
        "label": item["label"],
        "score": score,
        "display_score": display,
        "evidence_text": observation,
        "knowledge_text": knowledge_text,
        "knowledge_status": status,
        "evidence_refs": [
            {
                "run_id": run_id,
                "reference": focus,
                "label": item["label"],
                "score": score,
            }
        ],
        "knowledge_refs": krefs,
    }


def validate_stub(
    candidate: Any,
    *,
    run_id: str,
    evidence: list[dict[str, Any]],
    focus: str,
    retrieval: dict[str, Any],
) -> list[str]:
    """Fail closed against the server's own run and fresh retrieval results."""
    if not isinstance(candidate, dict):
        return ["invalid_candidate"]
    try:
        expected = make_stub(run_id, evidence, focus, retrieval)
    except (ValueError, KeyError, TypeError):
        return ["trusted_context_unavailable"]
    issues = []

    def same(a: Any, b: Any) -> bool:
        try:
            return json.dumps(a, sort_keys=True, allow_nan=False) == json.dumps(
                b, sort_keys=True, allow_nan=False
            )
        except (TypeError, ValueError):
            return False

    if not same(candidate.get("evidence_refs"), expected["evidence_refs"]):
        issues.append("evidence_reference_mismatch")
    if not same(candidate.get("knowledge_refs"), expected["knowledge_refs"]):
        issues.append("knowledge_reference_mismatch")
    if not same(candidate, expected):
        issues.append("output_mismatch")
    return issues
