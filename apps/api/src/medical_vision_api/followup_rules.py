"""Local deterministic evidence-only follow-up; never calls an external service."""

import re
import unicodedata
from typing import Any

from .followup_intent import LATERALITY_QUERY, LOCATION_QUERY
from .run_contract import LABELS

MEDICAL_DECISIONS = ("确诊", "诊断", "治疗", "用药", "手术", "患病概率", "患病率")
LOCATION_QUESTIONS = ("侧别", "左侧", "右侧", "位置", "区域", "范围")


def answer_question(
    question: str, evidence: list[dict[str, Any]], previous: str | None, model: str
) -> dict:
    normalized = unicodedata.normalize("NFKC", question).upper()
    refs = set(re.findall(r"E\d+", normalized))
    if any(ref not in {f"E{i}" for i in range(1, 6)} for ref in refs) or len(refs) > 1:
        return {
            "text": "该证据编号不存在或问题包含多个编号，请指定当前运行的一项证据。",
            "references": [],
            "focus": None,
        }
    labels = {f"E{i}" for i, label in enumerate(LABELS, 1) if label in question}
    if len(refs | labels) > 1:
        return {"text": "请指定当前运行的一项证据。", "references": [], "focus": None}
    focus = next(iter(refs | labels), None)
    laterality = bool(LATERALITY_QUERY.search(normalized))
    if focus is None and (
        laterality or any(word in question for word in ("这项", "这个", "这条", "它", "为什么", "该项", "依据在哪"))
    ):
        focus = previous
    if any(word in question for word in MEDICAL_DECISIONS):
        return {"text": "当前研究证据不能用于诊断、判断患病概率或决定治疗；这类问题超出证据追问范围。", "references": [focus] if focus else [], "focus": focus}
    if laterality and focus == "E3":
        return {
            "text": "这张片的现有资料没有标明积液在左侧还是右侧，当前无法判断。",
            "references": [focus],
            "focus": focus,
        }
    if LOCATION_QUERY.search(question) or any(word in question for word in LOCATION_QUESTIONS):
        return {
            "text": "当前证据未提供可定位区域或侧别，不能据标签或分数推断位置、范围或侧别。",
            "references": [focus] if focus else [],
            "focus": focus,
        }
    if focus is None:
        return {
            "text": "当前问题没有可确定的证据依据，请指定 E1–E5 或对应标签；诊断和通用知识问答不在本功能范围。",
            "references": [],
            "focus": None,
        }
    item = next((x for x in evidence if x.get("reference") == focus), None)
    if not item:
        return {"text": "当前运行没有对应证据。", "references": [], "focus": None}
    score = item.get("score")
    score_text = (
        "该项分数缺失，不能按零分处理。"
        if score is None
        else f"模型分数为 {score:.4f}。"
    )
    source = f"该项来自当前运行的研究模型证据快照（模型：{model or '未提供'}）。"
    limit = "该分数未经校准，不代表患病概率、诊断或判断把握；低分不能排除疾病。"
    evidence_path = f"打开 {focus} 依据查看模型版本和分数原值。"
    if any(word in question for word in ("依据", "来源", "出处", "原值")):
        text = f"{item['label']}（{focus}）：{source}{score_text}{evidence_path}"
    else:
        text = f"{item['label']}（{focus}）：{score_text}{limit}{evidence_path}"
    return {
        "text": text,
        "references": [focus],
        "focus": focus,
    }
