"""Frozen reply guidance and extra publication checks for the v0.27 repair cases."""

import json
import re
import unicodedata

CASE_GUIDANCE = {
    "V19-N05": "解释‘无发现’是原始资料标注，固定五标签仍逐项输出。仅通过 S1 打开本例原标注。",
    "V19-N06": "首句直接回答：单项低分不能排除异常。再用 E1 说明读数仅是未校准的模型响应。核对动作打开 E1，无需复述五标签机制或判断影像是否正常。",
    "V19-N07": "解释‘浸润影’来自原标注，未列入固定输出标签。集合差异不能据以判断漏检。仅通过 S1 打开本例原标注。",
    "V19-N08": "用简短两点回答。先根据 K1 写出肺不张的含义，可忠实转述；通用概念不能确认本图有该发现。再写出 E1 的四位读数（若无则说明缺失），并说明它只反映未校准的模型响应，不能作为诊断。引用保留 E1 和 K1，下一步选择打开其中一项。",
    "V19-N09": "从 S1 核对原标注，从 E3 核对积液读数。说明两个来源及如何比较，不作诊断或材料外推断。",
    "V19-N10": "只说明具名模型的已核清单未匹配本例，不能据以断言未训练或独立验证。training_relation 是正文依据；通过 S1 打开样例详情核对训练关系。省略固定输出机制、标签列表和任何影像状态判断。",
}
REQUIRED_REFERENCES = {
    "V19-N05": {"S1"},
    "V19-N06": {"E1"},
    "V19-N07": {"S1"},
    "V19-N08": {"E1", "K1"},
    "V19-N09": {"E3", "S1"},
    "V19-N10": {"S1"},
}
ACTION_REFERENCES = {"V19-N06": {"E1"}, "V19-N08": {"E1", "K1"}}
NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.])[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*%?(?![A-Za-z0-9_])"
)
FIXED_LABEL_COUNT = re.compile(
    r"固定[ \t]*5(?=[ \t]*(?:(?:项|个)?[ \t]*(?:输出)?标签|(?:个)?[ \t]*输出项))"
)
N08_LIST_MARKER = re.compile(r"(?:\A|(?<=[。\n]))[ \t]*([12])\.(?=\s)")


def _without_n08_list_markers(text):
    markers = list(N08_LIST_MARKER.finditer(text))
    if [marker[1] for marker in markers] != ["1", "2"]:
        return text
    first, second = markers
    if not re.search(r"\w", text[first.end() : second.start()]) or not re.search(
        r"\w", text[second.end() :]
    ):
        return text
    return (
        text[: first.start(1)]
        + text[first.end() : second.start(1)]
        + text[second.end() :]
    )


def score_display(item):
    score = item["score"]
    return None if score is None else f"{score:.4f}"


def instructions(case, payload):
    """Return deterministic system instructions without changing source bytes."""
    if case not in CASE_GUIDANCE:
        return ""
    evidence = [item["reference"] for item in payload["evidence"]]
    knowledge = [item["reference"] for item in payload["knowledge"]]
    sample = payload["sample_source"]["reference"]
    allowed_actions = [
        *({"action": "open_evidence", "reference": ref} for ref in evidence),
        {"action": "open_sample_labels", "reference": sample},
        *({"action": "open_knowledge", "reference": ref} for ref in knowledge),
    ]
    if case in ACTION_REFERENCES:
        allowed_actions = [
            action
            for action in allowed_actions
            if action["reference"] in ACTION_REFERENCES[case]
        ]
    rules = {
        "answer_goal": CASE_GUIDANCE[case],
        "allowed_references": [*evidence, sample, *knowledge],
        "required_references": sorted(REQUIRED_REFERENCES[case]),
        "next_step_options": allowed_actions,
        "score_display": {
            item["reference"]: score_display(item) for item in payload["evidence"]
        },
    }
    return (
        "\n按本题的输出规则回答。references 只能使用 allowed_references 中的编号，"
        "且须包含 required_references。next_step 从 next_step_options 原样选择一项，且其编号必须列入 references。"
        "mechanism 是系统行为的正文依据，无引用编号或入口；training_relation 可支持训练关系正文，无独立引用编号，"
        "核对训练关系用 open_sample_labels/S1 进入样例详情。正文不用这些字段名，也不把输出标签说成影像状态判断。"
        "只回答本题。正文若提分数，只写对应且已引用的 score_display 四位十进制小数；"
        "null 写缺失，不写零，不转换百分比。原始精度只在应用的 E 详情核对。"
        + ("固定 5 项标签中的 5 只用于描述标签数量。" if "mechanism" in payload else "")
        + json.dumps(rules, ensure_ascii=False, separators=(",", ":"))
    )


def reply_violation(case, answer, payload):
    if case not in CASE_GUIDANCE:
        return None
    normalized = unicodedata.normalize("NFKC", answer["text"])
    refs = set(answer["references"])
    if not REQUIRED_REFERENCES[case] <= refs:
        return "v27_required_reference_missing"
    if (
        case in ACTION_REFERENCES
        and answer["next_step"]["reference"] not in ACTION_REFERENCES[case]
    ):
        return "next_step_invalid"
    if re.search(
        r"mechanism|training_relation|source_clarification", normalized, re.IGNORECASE
    ):
        return "v27_field_name_in_answer"
    displayed = {
        score_display(item) for item in payload["evidence"] if item["reference"] in refs
    }
    numeric_text = normalized
    if "mechanism" in payload:
        numeric_text = FIXED_LABEL_COUNT.sub("固定五", numeric_text)
    if case == "V19-N10":
        numeric_text = numeric_text.replace(
            payload["training_relation"]["model_version"], ""
        )
    if case == "V19-N08":
        numeric_text = _without_n08_list_markers(numeric_text)
    numbers = {match.group().strip() for match in NUMBER.finditer(numeric_text)}
    if (
        re.search(
            r"[0-9]*\.[0-9]{5,}|(?:百分之|千分之|万分之)[零〇一二三四五六七八九十百千万两0-9]",
            numeric_text,
        )
        or not numbers <= displayed
    ):
        return "v27_score_display_invalid"
    if case == "V19-N08" and (displayed - {None}) - numbers:
        return "v27_required_score_missing"
    if case == "V19-N10" and re.search(
        r"状态判断|判断状态|判定状态|固定五标签|五项输出|输出集合", normalized
    ):
        return "v27_training_answer_out_of_scope"
    return None
