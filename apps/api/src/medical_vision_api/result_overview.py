"""A local description of frozen Evidence, with no diagnostic inference."""

from .run_contract import LABELS, evidence_items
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
