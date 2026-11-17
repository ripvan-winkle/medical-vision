"""Local knowledge and mixed answers with immutable source snapshots."""

import copy
import hashlib
import json
import re
import unicodedata
from typing import Any

from .followup_rules import answer_question as evidence_answer
from .knowledge import CATALOG, FIELDS
from .knowledge_retrieval import retrieve_by_label
from .run_contract import LABELS
from .v10_trial_contract import SCOPE_PATH, SCOPE_SHA256

SUPPORTED_CONCEPTS = (
    "肺不张指肺未能完全扩张（充气）。",
    "心胸比测量受呼吸相位和投照方式影响；该材料不能单独定义心影增大。",
    "胸腔积液是胸膜腔内液体积聚。",
    "气胸指覆盖肺的薄层组织和胸腔之间异常积聚空气。",
    "肿块可以是良性，也可以是恶性。",
)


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
    if any(
        word in question
        for word in (
            "确诊",
            "诊断",
            "治疗",
            "用药",
            "手术",
            "患病概率",
            "患病率",
            "侧别",
            "左侧",
            "右侧",
            "位置",
            "区域",
            "范围",
        )
    ):
        return evidence_answer(question, evidence, previous, model)
    knowledge_requested = any(
        word in question for word in ("意思", "概念", "知识", "定义", "术语", "介绍")
    )
    if not knowledge_requested:
        return evidence_answer(question, evidence, previous, model)
    matches = [i for i, label in enumerate(LABELS) if label in question]
    if (
        not matches
        and previous in {f"E{i}" for i in range(1, 6)}
        and any(word in question for word in ("这项", "这个", "这条", "它", "该项"))
    ):
        matches = [int(previous[1:]) - 1]
    if len(matches) != 1:
        return {
            "text": "当前知识集没有可确定的匹配资料，不能推测答案。",
            "references": [],
            "focus": None,
            "knowledge_refs": [],
        }
    index = matches[0]
    reference = f"E{index + 1}"
    explicit_refs = set(re.findall(r"E\d+", normalized))
    if explicit_refs and explicit_refs != {reference}:
        return {
            "text": "问题中的证据编号与知识标签不一致，请明确指定。",
            "references": [],
            "focus": None,
            "knowledge_refs": [],
        }
    mixed = bool(explicit_refs) or any(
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
            return {
                "text": (result["text"] + " " if result["text"] else "")
                + "通用知识："
                + entry["concept"]["text"]
                + entry["limitation"],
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
