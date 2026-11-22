"""Research evidence and deliberately narrow explanation/check contract."""

import hashlib
import math
import re
import unicodedata
from decimal import Decimal
from typing import Any

LABELS = ("肺不张", "心影增大", "积液", "气胸", "肿块")
READING_SCORE_THRESHOLD = 0.5
SENTENCE_END = re.compile(
    r"(?:[。！？!?；;]+|\.{3,}|…+|\.(?=$|[\s”’」』）)】》〉\]])|\r\n|[\r\n])"
    r"[”’」』）)】》〉\]]*[ \t]*(?:(?:\r\n|[\r\n])[ \t]*)*"
)
PROSE_NUMBER = re.compile(r"[0-9零〇一二三四五六七八九十百千万两壹贰叁肆伍陆柒捌玖拾佰仟]")
SCORE_MENTION = re.compile(r"(?:分数|评分|\bscore)\s*(?:为|是|[:=])?\s*(\d+(?:\.\d+)?)(?!\d|\.\d|\s*%)", re.IGNORECASE)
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


def explanation_selection(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Describe selection using the unrounded scores and the first maximum."""
    try:
        if items != evidence_items([item["score"] for item in items]):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    available = [item for item in items if item["score"] is not None]
    highest = max(available, key=lambda item: item["score"], default=None)
    return {
        "threshold": READING_SCORE_THRESHOLD,
        "highest_reference": highest["reference"] if highest else None,
        "above_threshold": [
            item["reference"] for item in available if item["score"] > READING_SCORE_THRESHOLD
        ],
    }


def explanation_focus(items: list[dict[str, Any]]) -> list[str] | None:
    """Select the first maximum and every score above the reading threshold."""
    selection = explanation_selection(items)
    if selection is None:
        return None
    included = set(selection["above_threshold"]) | {selection["highest_reference"]}
    return [item["reference"] for item in items if item["reference"] in included]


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
    items: list[dict[str, Any]], explanations: list[dict[str, Any]], *, locate_conflicts: bool = False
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
        label = entry.get("label")
        label_mismatch = label != expected[ref]["label"]
        score = entry.get("score")
        score_mismatch = isinstance(score, bool) or score != expected[ref]["score"]
        evidence_score = expected[ref]["score"]
        conflicts = [code for code, differs in (
            ("label_mismatch", label_mismatch), ("score_mismatch", score_mismatch)
        ) if differs]
        prose = entry.get("text")
        located = set()
        sentence_issues = []
        if isinstance(prose, str):
            body_sha256 = hashlib.sha256(prose.encode()).hexdigest()
            for number, sentence in enumerate(prose_sentences(prose), 1):
                normalized = unicodedata.normalize("NFKC", sentence)
                target = {"number": number, "text": sentence, "body_sha256": body_sha256}
                codes = ["numeric_text_review"] if PROSE_NUMBER.search(normalized) else []
                if locate_conflicts and label_mismatch and isinstance(label, str) and label.strip() and label in sentence:
                    codes.append("label_mismatch")
                    located.add("label_mismatch")
                if locate_conflicts:
                    for match in SCORE_MENTION.finditer(normalized):
                        reported_text = match.group(1)
                        reported = Decimal(reported_text)
                        if score_mismatch and type(score) in (int, float) and reported == Decimal(str(score)):
                            codes.append("score_mismatch")
                            located.add("score_mismatch")
                        elif evidence_score is not None:
                            tolerance = Decimal(5).scaleb(reported.as_tuple().exponent - 1)
                            if abs(reported - Decimal(str(evidence_score))) > tolerance:
                                sentence_issues.append({
                                    "code": "score_text_mismatch", "reference": ref,
                                    "reported_score": reported_text, "sentence_target": target,
                                })
                sentence_issues.extend({
                    "code": code, "reference": ref,
                    "sentence_target": target,
                } for code in dict.fromkeys(codes))
        issues.extend({"code": code, "reference": ref} for code in conflicts if code not in located)
        issues.extend(sentence_issues)
        if not isinstance(entry.get("text"), str) or not entry["text"].strip():
            issues.append({"code": "missing_text", "reference": ref})
    for ref in expected.keys() - seen:
        issues.append({"code": "missing_reference", "reference": ref})
    return issues
