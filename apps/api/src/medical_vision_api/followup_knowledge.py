"""Local knowledge and mixed answers with immutable source snapshots."""

import copy
import hashlib
import json
import re
import unicodedata
from typing import Any

from .followup_intent import LATERALITY_QUERY, LOCATION_QUERY, size_intent
from .followup_rules import LOCATION_QUESTIONS, MEDICAL_DECISIONS
from .followup_rules import answer_question as evidence_answer
from .knowledge import CATALOG, FIELDS
from .knowledge_retrieval import retrieve_by_label
from .mass_size import mass_size_answer
from .public_learning import (
    SYMPTOM_WORDS,
    canonical_learning,
    effusion_location_question,
    source_followup_question,
)
from .research_generation import concept_references, ordered_references, term_question
from .run_contract import LABELS
from .symptom_knowledge import pneumothorax_symptoms
from .teaching_answer import (
    LESSONS,
    effusion_location_answer,
    pleural_sources,
    pneumothorax_compound,
    pneumothorax_compound_answer,
)
from .v10_trial_contract import SCOPE_PATH, SCOPE_SHA256

SUPPORTED_CONCEPTS = (
    "肺不张指肺未能完全扩张（充气）。",
    "心胸比测量受呼吸相位和投照方式影响；该材料不能单独定义心影增大。",
    "胸腔积液是胸膜腔内液体积聚。",
    "气胸指覆盖肺的薄层组织和胸腔之间异常积聚空气。",
    "肿块是身体中的局灶性团块。它可能是良性的，也可能是恶性的。",
)
FOLLOWUP_KNOWLEDGE_IDS = frozenset({"K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "K9"})
CONTINUATION = re.compile(r"这项|这个|这条|它|该项|^\s*那|^\s*多大才算")


PERSONAL_SYMPTOMS = re.compile(
    r"(?:我|本人|患者|病人|孩子)(?:现在|最近|昨天|今天|刚刚|一直|有点|出现|感到|有|的)*"
    r"(?:胸痛|气短|咳嗽|胸闷|喘|呼吸困难|症状|胸口痛)"
    r"|(?:这|该|本)(?:张胸片|张片|张图|张|图|片).*(?:气胸|症状)"
    r"|(?:我|患者|病人).{0,10}(?:是不是|是否|得了|有气胸)"
)


def local_clinical_question(question: str) -> bool:
    return bool(SYMPTOM_WORDS.search(question) or PERSONAL_SYMPTOMS.search(question) or
                any(word in question for word in MEDICAL_DECISIONS))


def retrieve_followup_knowledge(label: str) -> dict:
    found = retrieve_by_label(label)
    if found["status"] != "read_failed":
        return found
    try:
        catalog = json.loads(CATALOG.read_bytes())
        if isinstance(catalog, dict):
            reference = f"E{LABELS.index(label) + 1}"
            entry = catalog.get(reference)
            if isinstance(entry, dict) and any(
                not isinstance(entry.get(key), str) or not entry[key].strip()
                for key in FIELDS
            ):
                return {"status": "content_missing", "entries": []}
    except (OSError, UnicodeError, ValueError, TypeError):
        pass
    return found


def requests_concept(question: str) -> bool:
    return term_question(question) or (
        any(word in question for word in ("意思", "知识", "介绍"))
        and not any(word in question for word in ("分数", "读数", "模型响应", "原值"))
    )


def answer_question(
    question: str, evidence: list[dict[str, Any]], previous: str | None, model: str
) -> dict:
    normalized = unicodedata.normalize("NFKC", question).upper()
    if PERSONAL_SYMPTOMS.search(normalized):
        return {"text": "本机资料仅用于学习，无法判断个人症状的原因或凭本图作出诊断。个人症状请由医务人员评估。",
                "references": [], "focus": None}
    if LATERALITY_QUERY.search(normalized):
        return evidence_answer(question, evidence, previous, model)
    if any(word in question for word in MEDICAL_DECISIONS):
        return evidence_answer(question, evidence, previous, model)
    size = size_intent(normalized)
    explicit_refs = set(re.findall(r"(?<![A-Z0-9])E\d+", normalized))
    refs = ordered_references(normalized)
    if not refs and previous in {f"E{i}" for i in range(1, 6)} and CONTINUATION.search(normalized):
        refs = [previous]
    if explicit_refs.issubset(refs) and pneumothorax_compound(normalized, refs):
        return pneumothorax_compound_answer(pleural_sources())
    if explicit_refs.issubset(refs) and effusion_location_question(normalized, refs):
        return effusion_location_answer()
    concept = canonical_learning(normalized, refs, mode="qwen")
    if concept and (lesson := LESSONS.get(concept[0])):
        return lesson.local()
    if source_followup_question(normalized):
        return {"text": "当前正文没有可核对的对应出处。可从已有回答打开原文，或重新指定要了解的主题。",
                "references": [], "focus": None}
    if SYMPTOM_WORDS.search(normalized):
        if refs == ["E4"] and explicit_refs.issubset(refs):
            return pneumothorax_symptoms()
        return {"text": "本机没有可核对的对应症状资料。请明确要了解的术语。",
                "references": [], "focus": None, "knowledge_refs": []}
    if size == "image_measurement":
        focus = refs[0] if len(refs) == 1 and (not explicit_refs or explicit_refs == {refs[0]}) else None
        topic = f"可查看 {focus} 的分类依据，分数不能换算成尺寸。" if focus else "分类分数不能换算成尺寸。"
        return {
            "text": "本图结果只提供分类模型分数，没有影像尺寸或直径的测量值。" + topic,
            "references": [focus] if focus else [],
            "focus": focus,
        }
    if LOCATION_QUERY.search(normalized) or any(word in question for word in LOCATION_QUESTIONS):
        return evidence_answer(question, evidence, previous, model)
    knowledge_requested = size == "term_size" or requests_concept(normalized)
    if not knowledge_requested:
        return evidence_answer(question, evidence, previous, model)
    if size is None and len(refs) > 1 and explicit_refs.issubset(refs):
        concepts = [answer_question(f"术语 {label}", evidence, None, model)
                    for ref in concept_references(normalized) or refs
                    for label in (LABELS[int(ref[1:]) - 1],)]
        return {
            "text": "\n".join(answer["text"] for answer in concepts),
            "references": [ref for answer in concepts for ref in answer["references"]],
            "focus": None,
            "knowledge_refs": [item for answer in concepts for item in answer["knowledge_refs"]],
        }
    if len(refs) != 1:
        return {
            "text": ("问题中的证据编号与知识标签不一致，请明确指定。" if explicit_refs and refs else
                     "这轮没有明确的术语。请说明想了解哪一项的尺寸界限。" if size == "term_size" else
                     "本机没有找到能回答该术语的资料。可输入完整术语；分类分数只能在明确询问时核对。"),
            "references": [],
            "focus": None,
            "knowledge_refs": [],
        }
    reference = refs[0]
    index = int(reference[1:]) - 1
    if explicit_refs and explicit_refs != {reference}:
        return {
            "text": "问题中的证据编号与知识标签不一致，请明确指定。",
            "references": [],
            "focus": None,
            "knowledge_refs": [],
        }
    if reference == "E5":
        if size == "term_size":
            return mass_size_answer()
        if "结节" in normalized and any(word in normalized for word in ("区别", "区分", "差别")):
            answer = mass_size_answer()
            return {**answer, "text": answer["text"] +
                    "本机还没有可以回查的肺小结节分档资料，无法核对完整区别。"}
    mixed = size is None and any(
        word in question for word in ("分数", "证据", "本次运行", "本图")
    )
    result = (
        evidence_answer(question, evidence, previous, model)
        if mixed
        else {"text": "", "references": [], "focus": None}
    )
    found = retrieve_followup_knowledge(LABELS[index])
    if found["status"] == "matched":
        entries = found.get("entries", [])
        if len(entries) != 1 or entries[0].get("knowledge_id") != f"K{index + 1}":
            found = {"status": "read_failed"}
        else:
            try:
                raw = SCOPE_PATH.read_bytes()
                if hashlib.sha256(raw).hexdigest() != SCOPE_SHA256:
                    raise ValueError("unrecognized scope")
                data = json.loads(raw)
                approved = [
                    x["knowledge"]
                    for x in data["cases"]
                    if x["knowledge"]["reference"] == f"K{index + 1}"
                ]
                if len(approved) != 1 or not isinstance(
                    approved[0].get("excerpt"), str
                ):
                    raise ValueError("missing approved passage")
                entry = copy.deepcopy(entries[0])
                entry["excerpt"]["text"] = approved[0]["excerpt"]
                entry["concept"]["text"] = SUPPORTED_CONCEPTS[index]
            except (OSError, UnicodeError, ValueError, KeyError, TypeError):
                return {
                    "text": (result["text"] + " " if result["text"] else "")
                    + "通用知识读取失败，暂时无法提供原文。",
                    "references": result["references"],
                    "focus": result["focus"],
                    "knowledge_refs": [],
                }
            snapshot = {
                "reference": entry["knowledge_id"],
                "corpus_version": data["version"],
                "catalog_sha256": SCOPE_SHA256,
                "entry": entry,
            }
            definition = (
                entry["concept"]["text"] + f"可查看 {entry['knowledge_id']} 了解良恶性术语背景。"
                if index == 4 else entry["concept"]["text"] + entry["limitation"]
            )
            text = (
                f"现有获准资料没有给出「{LABELS[index]}」可引用的尺寸界限。"
                + f"{entry['knowledge_id']} 提供相关术语背景。"
                if size == "term_size" else "通用知识：" + definition
            )
            return {
                "text": (result["text"] + " " if result["text"] else "")
                + text,
                "references": [*result["references"], entry["knowledge_id"]],
                "focus": reference,
                "knowledge_refs": [snapshot],
            }
    message = {
        "read_failed": "通用知识读取失败，暂时无法提供原文。",
        "content_missing": "通用知识资料内容缺失，暂时无法提供原文。",
        "no_match": "当前知识集没有与该标签匹配的资料。",
    }.get(found["status"], "通用知识读取失败，暂时无法提供原文。")
    return {
        "text": (result["text"] + " " if result["text"] else "") + message,
        "references": result["references"],
        "focus": result["focus"],
        "knowledge_refs": [],
    }
