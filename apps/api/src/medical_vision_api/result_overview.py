"""A local description of frozen Evidence, with no diagnostic inference."""

from .review_drafts import digest
from .run_contract import LABELS, evidence_items, explanation_focus
from .sample_learning import for_sample_input

LIMITATION = "分数未经校准，仅表示本次模型响应。原标注、模型响应和工程核对均不能用于诊断。"
FOCUS = ("E4", "E3", "E1", "E1", "E3")


def result_overview(run_id, source_kind, evidence):
    if not evidence:
        return None
    try:
        items = evidence["items"]
        if items != evidence_items([item["score"] for item in items]):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    sample = (
        for_sample_input(source_kind, evidence.get("input_sha256"))
        if evidence.get("is_synthetic") is False else None
    )
    available = sum(item["score"] is not None for item in items)
    focus = FOCUS[int(sample["sample_id"].split("-")[-1]) - 1] if sample else next(
        (item["reference"] for item in items if item["score"] is not None), "E1",
    )
    selected = items[int(focus[-1]) - 1]
    sentences = []
    if sample:
        registered = sample["source_labels"]
        original = "、".join(
            "No Finding（数据集标记无发现）" if item["name"] == "No Finding" else item["meaning"]
            for item in registered
        )
        matched = [item["reference"] for item in registered if item["reference"]]
        if matched:
            overlap = "、".join(f"{LABELS[int(ref[-1]) - 1]}（{ref}）" for ref in matched)
            coverage = f"其中 {overlap} 与固定五项重合。"
            if len(matched) != len(registered):
                coverage += "其余原标注在固定五项之外。"
        elif registered[0]["name"] == "No Finding":
            coverage = "这是原资料的标记，不能代替本次五项模型响应。"
        else:
            coverage = "该标注在模型的固定五项之外。"
        sentences.append({"id": "annotation", "text": f"原资料标为「{original}」。{coverage}", "sample": True})
    score = selected["score"]
    score_text = (
        f"本次同一模型对{selected['label']}（{focus}）的响应为 {score:.4f}。"
        if score is not None else f"本次{selected['label']}（{focus}）缺少分数。"
    )
    sentences.append({"id": "response", "text": score_text, "reference": focus, "sample": sample is not None})
    sentences.append({
        "id": "next",
        "text": sample["question"] if sample else "可从这一项打开原值、模型及来源，核对本次输出。",
        "reference": focus,
    })
    return {
        "version": "run-result-overview-v1",
        "run_id": str(run_id),
        "basis": "local_evidence",
        "available": available,
        "total": len(items),
        "model_version": evidence.get("model_version"),
        "sample": sample,
        "sentences": sentences,
        "limitation": LIMITATION,
    }


LOCAL_SCORE_LIMITATION = "这是未经校准的研究模型分数，不代表患病概率、判断把握或病情严重程度；低分也不能排除疾病。"


def result_reading(evidence, explanation, overview, check):
    """Freeze the default item reading and its sources alongside the raw text."""
    focus = explanation_focus(evidence)
    if focus is None or not isinstance(explanation, dict):
        return None
    items = explanation.get("items")
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        return None
    sample = overview.get("sample") if overview else None
    local = explanation.get("source") == "local_rules"
    highest = max((item for item in evidence if item["score"] is not None),
                  key=lambda item: item["score"], default=None)
    inline = {
        issue["reference"] for issue in (check or {}).get("issues", [])
        if isinstance(issue, dict) and issue.get("reference") and issue.get("sentence_target")
    }
    entries = []
    for item in evidence:
        reference = item["reference"]
        if reference not in focus:
            continue
        matches = [original for original in items if original.get("reference") == reference]
        if len(matches) != 1:
            continue
        original = matches[0]
        text = None
        if local and original.get("label") == item["label"] and original.get("score") == item["score"]:
            reason = ("本项是本次最高模型响应，因此列入解读。" if item is highest
                      else "本项原始分数大于 0.5，因此列入解读。")
            labels = sample["source_labels"] if sample else []
            matched = next((label for label in labels if label["reference"] == reference), None)
            if matched:
                annotation = f"原资料标有{matched['meaning']}。"
            elif any(label["name"] == "No Finding" for label in labels):
                annotation = "原资料标记无发现，未单列本项。"
            elif sample:
                annotation = f"原资料未列{item['label']}，该项的参考状态仍未知。"
            else:
                annotation = "本次影像未提供可对照的样例原标注。"
            text = reason + annotation
        entries.append({"reference": reference, "text": text, "show_original": text is None or reference in inline})
    return {
        "version": "run-result-reading-v1",
        "focus": focus,
        "items": entries,
        "limitation": "0.5 仅用于选择解读条目。" + LIMITATION + "低分也不能排除疾病。",
        "common_original_limitation": LOCAL_SCORE_LIMITATION
        if local and any(isinstance(item.get("text"), str) and item["text"].endswith(LOCAL_SCORE_LIMITATION) for item in items)
        else None,
    }


def saved_reading_matches(source):
    if not isinstance(source, dict) or "result_reading" not in source:
        return True
    return source.get("reading_digest") == digest([source.get("result_overview"), source["result_reading"]])
