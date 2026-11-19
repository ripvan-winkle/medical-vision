"""Research evidence and deliberately narrow explanation/check contract."""

import hashlib
import math
import re
import unicodedata
from typing import Any

LABELS = ("肺不张", "心影增大", "积液", "气胸", "肿块")
SENTENCE_END = re.compile(
    r"(?:[。！？!?；;]+|\.{3,}|…+|\.(?=$|[\s”’」』）)】》〉\]])|\r\n|[\r\n])"
    r"[”’」』）)】》〉\]]*[ \t]*(?:(?:\r\n|[\r\n])[ \t]*)*"
)
PROSE_NUMBER = re.compile(r"[0-9零〇一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾佰仟]")
CONCEPTS = (
    "肺组织部分或全部含气减少。",
    "心脏轮廓在影像上显得增大。",
    "胸膜腔内出现液体。",
    "胸膜腔内出现气体。",
    "肺部可见局灶性占位，性质需结合其他信息判断。",
)


def evidence_items(values: list[float | None]) -> list[dict[str, Any]]:
    if len(values) != len(LABELS):
        raise ValueError("expected five scores")
    result = []
    for index, (label, value) in enumerate(zip(LABELS, values, strict=True), 1):
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not 0 <= value <= 1
        ):
            raise ValueError("invalid score")
        result.append({"reference": f"E{index}", "label": label, "score": value})
    return result


def explanation_request(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "evidence": [
            {k: item[k] for k in ("reference", "label", "score")} for item in items
        ]
    }


def prose_sentences(prose: str):
    # Match the editor's sentence boundaries. Store ordinals, not Python offsets.
    start = 0
    for boundary in SENTENCE_END.finditer(prose):
        sentence = prose[start:boundary.end()].strip()
        if sentence:
            yield sentence
        start = boundary.end()
    if sentence := prose[start:].strip():
        yield sentence


def check_explanations(
    items: list[dict[str, Any]], explanations: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    expected = {item["reference"]: item for item in items}
    seen = set()
    issues = []
    for entry in explanations:
        ref = entry.get("reference")
        if not isinstance(ref, str) or ref not in expected:
            issues.append({"code": "unknown_reference", "reference": str(ref)})
            continue
        if ref in seen:
            issues.append({"code": "duplicate_reference", "reference": ref})
        seen.add(ref)
        if entry.get("label") != expected[ref]["label"]:
            issues.append({"code": "label_mismatch", "reference": ref})
        score = entry.get("score")
        if isinstance(score, bool) or score != expected[ref]["score"]:
            issues.append({"code": "score_mismatch", "reference": ref})
        prose = entry.get("text")
        if isinstance(prose, str):
            body_sha256 = hashlib.sha256(prose.encode()).hexdigest()
            for number, sentence in enumerate(prose_sentences(prose), 1):
                if PROSE_NUMBER.search(unicodedata.normalize("NFKC", sentence)):
                    issues.append({
                        "code": "numeric_text_review",
                        "reference": ref,
                        "sentence_target": {
                            "number": number, "text": sentence, "body_sha256": body_sha256,
                        },
                    })
        if not isinstance(entry.get("text"), str) or not entry["text"].strip():
            issues.append({"code": "missing_text", "reference": ref})
    for ref in expected.keys() - seen:
        issues.append({"code": "missing_reference", "reference": ref})
    return issues
