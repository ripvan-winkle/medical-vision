"""Local knowledge and mixed answers with immutable source snapshots."""

import copy
import hashlib
import json
import re
import unicodedata
from typing import Any

from .followup_intent import size_intent
from .followup_rules import LOCATION_QUESTIONS, MEDICAL_DECISIONS
from .followup_rules import answer_question as evidence_answer
from .knowledge import CATALOG, FIELDS
from .knowledge_retrieval import retrieve_by_label
from .mass_size import mass_size_answer
from .research_generation import ordered_references, term_question
from .run_contract import LABELS
from .v10_trial_contract import SCOPE_PATH, SCOPE_SHA256

SUPPORTED_CONCEPTS = (
    "肺不张指肺未能完全扩张（充气）。",
    "心胸比测量受呼吸相位和投照方式影响；该材料不能单独定义心影增大。",
    "胸腔积液是胸膜腔内液体积聚。",
    "气胸指覆盖肺的薄层组织和胸腔之间异常积聚空气。",
    "肿块是身体中的局灶性团块。它可能是良性的，也可能是恶性的。",
)
FOLLOWUP_KNOWLEDGE_IDS = frozenset({"K1", "K2", "K3", "K4", "K5", "K6"})
CONTINUATION = re.compile(r"这项|这个|这条|它|该项|^\s*那|^\s*多大才算")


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


def answer_question(
    question: str, evidence: list[dict[str, Any]], previous: str | None, model: str
) -> dict:
    normalized = unicodedata.normalize("NFKC", question).upper()
    if any(word in question for word in MEDICAL_DECISIONS):
        return evidence_answer(question, evidence, previous, model)
    size = size_intent(normalized)
    explicit_refs = set(re.findall(r"(?<![A-Z0-9])E\d+", normalized))
    refs = ordered_references(normalized)
    if not refs and previous in {f"E{i}" for i in range(1, 6)} and CONTINUATION.search(normalized):
        refs = [previous]
    if size == "image_measurement":
        focus = refs[0] if len(refs) == 1 and (not explicit_refs or explicit_refs == {refs[0]}) else None
        topic = f"可查看 {focus} 的分类依据，分数不能换算成尺寸。" if focus else "分类分数不能换算成尺寸。"
        return {
            "text": "本图结果只提供分类模型分数，没有影像尺寸或直径的测量值。" + topic,
            "references": [focus] if focus else [],
            "focus": focus,
        }
    if any(word in question for word in LOCATION_QUESTIONS):
        return evidence_answer(question, evidence, previous, model)
    knowledge_requested = size == "term_size" or term_question(normalized) or (
        any(word in question for word in ("意思", "知识", "介绍"))
        and not any(word in question for word in ("分数", "读数", "模型响应", "原值"))
    )
    if not knowledge_requested:
        return evidence_answer(question, evidence, previous, model)
    if len(refs) != 1:
        return {
            "text": ("问题中的证据编号与知识标签不一致，请明确指定。" if explicit_refs and refs else
                     "这轮没有明确的术语。请说明想了解哪一项的尺寸界限。" if size == "term_size" else
                     "当前知识集没有可确定的匹配资料，不能推测答案。"),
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
    if size == "term_size" and reference == "E5":
        return mass_size_answer()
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
