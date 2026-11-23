"""Deterministic answers for the frozen sample questions, using the selected Run."""

from .followup_intent import LATERALITY_QUERY
from .followup_knowledge import answer_question
from .followup_rules import LOCATION_QUESTIONS, MEDICAL_DECISIONS
from .sample_learning import for_sample_input
from .v19_grounded_contract import CASES

FIXED_OUTPUT = "模型对固定五个标签逐项输出，不读取数据集原标注。"
SCORE_LIMIT = "分数未经校准，不能用来判断患病概率或作出诊断。"


def sample_for_body(snapshot):
    source = snapshot["source_snapshot"]
    if source.get("is_synthetic") is False:
        return for_sample_input(source.get("source_kind"), source.get("input_sha256"))
    return None


def sample_questions(snapshot):
    sample = sample_for_body(snapshot)
    return [
        spec["question"] for spec in CASES.values()
        if sample and spec["sample_id"] == sample["sample_id"]
    ]


def answer_annotation_question(question, sample, item):
    if ("原标注" not in question or LATERALITY_QUERY.search(question)
            or any(word in question for word in (*MEDICAL_DECISIONS, *LOCATION_QUESTIONS))):
        return None
    reference, label = item["reference"], item["label"]
    annotations = "、".join(source["meaning"] for source in sample["source_labels"])
    original = f"本例数据集原标注记录的是{annotations}。"
    next_step = f"可打开本例原标注与 {reference} 依据并排核对。"
    if any(word in question for word in ("一回事", "一样吗", "相同吗", "区别", "不同", "怎么对照", "如何对照")):
        score = item["score"]
        reading = "分数缺失" if score is None else f"分数为 {score:.4f}"
        matching = next((source for source in sample["source_labels"] if source["reference"] == reference), None)
        comparison = (
            f"可按{matching['meaning']}对照这两个来源。"
            if matching else f"本例原标注未列{label}，不能凭这一点推断漏标或疾病有无。"
        )
        return (
            f"两者来自不同来源。{original}{reference} {label}的{reading}，是此次研究模型对这项标签的响应。"
            f"{comparison}原标注和模型分数都不能作为诊断。{next_step}"
        )
    if "为什么" in question and any(word in question for word in ("分数", "读数", "输出")):
        return f"{FIXED_OUTPUT}{reference} {label}属于固定输出项。{original}{SCORE_LIMIT}{next_step}"
    return None


def answer_sample_question(question, snapshot, sample):
    case = next((
        case for case, spec in CASES.items()
        if spec["sample_id"] == sample["sample_id"] and spec["question"] == question
    ), None)
    if case is None:
        return None

    items = {item["reference"]: item for item in snapshot["evidence"]}
    refs = list(CASES[case]["references"])

    def score(reference):
        item = items[reference]
        value = item["score"]
        display = "分数缺失" if value is None else f"{value:.4f}"
        return f"{reference} {item['label']} {display}"

    annotations = "、".join(label["meaning"] for label in sample["source_labels"])
    original = f"本例数据集原标注为{annotations}。"
    separate = FIXED_OUTPUT
    limit = SCORE_LIMIT
    sample_step = "可打开本例原标注核对数据集记录。"
    evidence_step = "打开 {reference} 依据，可核对当前 Run 的模型版本和分数原值。"
    if case in {"V19-N04", "V19-N10"} and snapshot["model"] != sample["training_model"]:
        return {
            "text": "已核训练清单对应另一模型，本次 Run 的训练关系无法从这份清单确认。可打开本例原标注核对清单版本。",
            "references": [],
            "focus": None,
        }
    if case == "V19-N01":
        text = f"气胸是模型固定输出项之一。{separate}{original}两套标签不同，不能据此推断漏标或病变共存。{limit}{sample_step}"
    elif case == "V19-N02":
        text = f"{score('E4')}。该分数用于比较同一模型对同一标签的响应强弱。{limit}{evidence_step.format(reference='E4')}"
    elif case == "V19-N03":
        text = f"{original}{score('E1')}、{score('E3')}是模型响应。标签名称重合时可以逐项对照，分数不能替代原标注，原标注也不等同于当前专业复核。{sample_step}"
    elif case == "V19-N04":
        text = "本例出现在该模型已核对的留出清单，未列入该清单所对应的训练子集。这个关系只适用于已核清单及对应模型，不能据此把单例分数当成性能或临床结论。可打开本例原标注中的训练资料关系核对。"
    elif case == "V19-N05":
        text = f"‘无发现’是数据集记录。{separate}原标注不会关闭任何输出项，五项输出也不能据此认定有异常。{sample_step}"
    elif case == "V19-N06":
        text = f"不能用低分排除任何问题。分数只反映该模型对相同标签的响应强弱。{limit}{evidence_step.format(reference='E1')}"
    elif case == "V19-N07":
        text = f"‘浸润影’属于本例数据集原标注，未列入此模型的固定五个输出标签。{separate}没有对应输出项不能据以判为漏检。{sample_step}"
    elif case == "V19-N08":
        return answer_question("E1 的分数及肺不张的概念是什么？", snapshot["evidence"], "E1", snapshot["model"])
    elif case == "V19-N09":
        text = f"先打开本例原标注核对{annotations}，再打开 E3 核对模型的胸腔积液读数。两项属于不同标签，不能用一个判断另一个。{limit}"
    else:
        text = "未匹配表示这张样例没有在已核对的清单中匹配到。清单覆盖有限，无法据此判定样例是否见过训练，也无法证明它是独立验证样本。可打开本例原标注中的训练资料关系核对。"
    return {"text": text, "references": refs, "focus": refs[0] if len(refs) == 1 else None}
