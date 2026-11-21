"""Local comparison of two frozen Evidence values and their registered labels."""

import re
import unicodedata

from .followup_rules import LOCATION_QUESTIONS, MEDICAL_DECISIONS
from .run_contract import LABELS

REFERENCES = tuple(f"E{i}" for i in range(1, len(LABELS) + 1))


def comparison_references(question, previous=()):
    if any(word in question for word in (*MEDICAL_DECISIONS, *LOCATION_QUESTIONS)):
        return []
    normalized = unicodedata.normalize("NFKC", question)
    named = set(re.findall(r"E\d+", normalized.upper()))
    named.update(ref for ref, label in zip(REFERENCES, LABELS, strict=True) if label in normalized)
    if len(named) == 2 and named.issubset(REFERENCES):
        return [ref for ref in REFERENCES if ref in named]
    if not named and len(previous) == 2 and "原标注" in normalized and any(
        word in normalized for word in ("哪个", "哪项", "哪一项", "有没有", "有吗")
    ):
        return [ref for ref in REFERENCES if ref in previous]
    return []


def answer_comparison(references, evidence, sample):
    selected = [item for item in evidence if item["reference"] in references]
    if len(selected) != 2:
        raise ValueError("invalid comparison evidence")
    labels = sample["source_labels"] if sample else []
    readings = []
    for item in selected:
        ref, label, score = item["reference"], item["label"], item["score"]
        original = next((source for source in labels if source["reference"] == ref), None)
        score_text = "分数缺失" if score is None else f"原始分数 {score}"
        if original:
            annotation = f"原标注有{original['meaning']}"
        elif sample:
            annotation = f"原标注未列{label}，参考状态未知"
        else:
            annotation = "未提供可对照的样例原标注"
        readings.append(f"{ref} {label}：{score_text}。{annotation}。")
    scores = [item["score"] for item in selected]
    if None in scores:
        ordering = "至少一项分数缺失，无法比较数值。"
    elif scores[0] == scores[1]:
        ordering = "两项的原分数值相同。"
    else:
        higher = selected[int(scores[1] > scores[0])]
        ordering = f"{higher['reference']} 的原分数值较高。"
    annotation_detail = (
        "本例原资料还可核对完整标注：" + "、".join(item["meaning"] for item in labels) + "。"
        if labels else ""
    )
    return {
        "text": "\n".join([
            *readings,
            ordering + "分数未经校准，不说明哪个病变更严重，也无法从分数解释高低原因。",
            annotation_detail + f"先核对原标注，再分别打开 {references[0]} 和 {references[1]} 的依据。",
        ]),
        "references": references,
        "focus": None,
    }
