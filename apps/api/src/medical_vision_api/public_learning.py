"""Translate supported learning intents to public labels and fixed outbound prose."""

import re
import unicodedata

from .followup_intent import size_intent
from .run_contract import LABELS

PNEUMOTHORAX_SYMPTOMS = "气胸有哪些常见症状？"
PNEUMOTHORAX_SIGNS = "在胸部影像教学中，气胸有哪些影像征象？"
PNEUMOTHORAX_MECHANISM = "在一般教学中，气胸为什么可能导致气短？"
PLEURAL_IMAGE_COMPARISON = "在胸部影像教学中，胸腔积液和气胸在胸片上有哪些征象差别？"
PUBLIC_LABELS = dict(zip((f"E{i}" for i in range(1, 6)), LABELS, strict=True))
PUBLIC_LABELS["E3"] = "胸腔积液"
DEFINITION = re.compile(r"什么是|是什么|什么意思|是啥|叫啥|何谓|指什么|指的是什么|怎么定义|定义|术语|概念|含义|区别|差别|怎么回事|介绍|解释")
PRIVATE_OR_CASE = re.compile(
    r"我的|我有|我(?:最近|现在|今天|感觉|出现|患)|我.{0,8}(?:是不是|是否|得了|的胸片|的影像)|"
    r"自己|本人|患者|姓名|日期|医院|记录|档案|文件|附件|报告|分数|评分|读数|概率|"
    r"原标注|本图|这张|这片|这幅|该图|该片|当前(?:图|片|影像)|本次|确诊|诊断|治疗|用药|手术|"
    r"结节|肺炎|肺癌|身份证|电话|病历|我(?:胸痛|气短|咳嗽|胸闷|呼吸困难)"
)
IMAGE_SIGNS = re.compile(r"(?:胸片|X[ -]?线|影像).{0,18}(?:征象|表现)|(?:征象|表现).{0,18}(?:胸片|X[ -]?线|影像)", re.IGNORECASE)
GENERAL_IMAGE = re.compile(r"一般|通常|典型|教学")
SYMPTOM_WORDS = re.compile(r"症状|(?:哪些|有何|什么|常见).{0,4}表现")
MECHANISM = re.compile(r"(?:为什么|为何|怎么会|原因|机制|如何导致|如何引起)")
BREATHLESSNESS = re.compile(r"气短|呼吸困难|气促")
IMAGE_COMPARISON = re.compile(r"胸片|胸部X线|胸部影像", re.IGNORECASE)
PUBLIC_EQUIVALENCE = (
    "一回事", "同一回事", "同一件事", "同一概念", "一个意思", "同一个意思", "等于",
    "等同于", "相当于", "画等号", "划等号", "一码事", "是一样的", "一样吗",
)
COMPARE = re.compile("|".join(("区别", "差别", "区分", "对照", "比较", *PUBLIC_EQUIVALENCE)))
PUBLIC_TOPIC_ALIASES = {"E2": ("心影偏大", "心影扩大", "心影变大", "心影看起来大")}
_COURTESY_PREFIX = re.compile(r"^(?:(?:想请教一下|请教一下|打扰一下|麻烦问一下)[\s,，:：]*)+")
SOURCE_FOLLOWUP = re.compile(r"^(?:那|请问|可以|能否|能不能|能)?(?:看看|看|给我|说说)?(?:上一轮|上轮|刚才|上述|这条|这个|它的|(?:这些|那些|上述|刚才的)?症状(?:的)?)?(?:原文|出处|资料来源|来源)(?:在哪(?:里|儿)?|是什么|吗|呢)?[？?。！!]*$")


def uses_previous_topic(question):
    normalized = unicodedata.normalize("NFKC", question).strip()
    return not PRIVATE_OR_CASE.search(normalized) and (
        SOURCE_FOLLOWUP.fullmatch(normalized) or
        GENERAL_IMAGE.search(normalized) and IMAGE_SIGNS.search(normalized)
    )


def canonical_learning(question, references, *, mode, parent_labels=()):
    normalized = unicodedata.normalize("NFKC", question).strip()
    if PRIVATE_OR_CASE.search(normalized):
        return None
    inherited = list(parent_labels)
    if any(ref not in PUBLIC_LABELS for ref in inherited):
        return None
    if references and inherited and any(ref not in inherited for ref in references):
        return None
    sign_labels = references or inherited
    if set(sign_labels) == {"E3", "E4"} and IMAGE_COMPARISON.search(normalized) and COMPARE.search(normalized):
        return PLEURAL_IMAGE_COMPARISON, ["E3", "E4"]
    if sign_labels == ["E4"] and MECHANISM.search(normalized) and BREATHLESSNESS.search(normalized):
        return PNEUMOTHORAX_MECHANISM, sign_labels
    if inherited and SOURCE_FOLLOWUP.fullmatch(normalized):
        labels = "、".join(PUBLIC_LABELS[ref] for ref in inherited)
        return f"请核对{labels}上一轮学习回答的公开资料出处。", inherited
    if (mode == "knowledge" and sign_labels == ["E4"] and (not parent_labels or list(parent_labels) == ["E4"])
            and GENERAL_IMAGE.search(normalized) and IMAGE_SIGNS.search(normalized)):
        return PNEUMOTHORAX_SIGNS, sign_labels
    if "图上" in normalized or "片上" in normalized or IMAGE_SIGNS.search(normalized):
        return None
    if SYMPTOM_WORDS.search(normalized):
        if mode in ("qwen", "knowledge") and references == ["E4"] and not parent_labels:
            return PNEUMOTHORAX_SYMPTOMS, references
        return None
    if inherited:
        return None
    if size_intent(normalized) == "term_size" and references == ["E5"]:
        return "多大才算肿块", references
    if size_intent(normalized) or not references or not DEFINITION.search(normalized):
        return None
    labels = [PUBLIC_LABELS[ref] for ref in references]
    question = "什么是" + labels[0] if len(labels) == 1 else "请按顺序解释" + "、".join(labels) + "各指什么？"
    return question, references


def private_or_case_question(question):
    normalized = unicodedata.normalize("NFKC", question).strip()
    return bool(PRIVATE_OR_CASE.search(normalized) or size_intent(normalized) == "image_measurement")


# Rebuild from reviewed whole words. Reject any unrecognized span instead of
# deleting it and potentially changing a negation, qualifier, or private detail.
PUBLIC_WORDS = (
    *PUBLIC_EQUIVALENCE,
    *(alias for names in PUBLIC_TOPIC_ALIASES.values() for alias in names),
    "心脏", "心影", "轮廓", "本体", "实际", "真正", "真的", "变大", "增大", "扩大", "偏大",
    "看到", "看起来", "显得", "投照", "投影", "影像上", "胸部", "就", "也就是",
    "这种", "这类", "这方面", "这两种", "分别是",
    "胸腔积液", "胸膜腔积液", "肺不张", "心影增大", "积液", "气胸", "肺肿块", "肿块", "E1", "E2", "E3", "E4", "E5",
    "请问", "请", "想知道", "我需要知道", "我想了解", "我想知道", "能不能", "能否", "能", "可以", "帮我", "说说", "讲讲",
    "解释一下", "解释", "介绍一下", "介绍", "理解", "科普", "了解", "描述", "说明", "逐个", "逐项", "分开", "分别",
    "同时", "一并", "顺序", "什么是", "是什么", "是啥", "什么叫", "怎么回事", "指什么", "什么意思", "意思", "含义", "定义",
    "概念", "术语", "什么", "哪些", "哪种", "有何", "有何不同", "有何区别", "有哪些", "有没有", "有什么", "怎么", "如何",
    "为什么", "为何", "怎么会", "原因", "机制", "造成", "导致", "引起", "让人", "感到", "可能", "会", "能够", "可",
    "是否", "通常", "一般", "常见", "典型", "主要", "在", "按", "从", "与", "和", "跟", "同", "及", "或", "或者",
    "还是", "以及", "比较", "区别", "差别", "不同", "共同点", "区分", "对照", "相比", "相同", "不同点", "相似", "胸片上",
    "胸片", "看片", "X线片", "X线", "影像学", "影像", "直立位", "立位", "直立", "仰卧位", "仰卧", "平卧位", "平卧",
    "侧卧位", "侧位", "正位", "体位", "中", "上", "里", "时", "不", "不一定", "也不", "都不", "并不", "没有", "不能",
    "并非", "征象", "症状", "表现", "提示", "观察", "特点", "影像征象", "看片征象", "胸痛", "胸口疼痛", "气短", "呼吸困难",
    "气促", "咳嗽", "肺扩张", "肺部", "胸膜", "胸膜腔", "胸膜线", "肺纹理", "肋膈角", "大小", "多大才算", "多大", "尺寸",
    "界限", "阈值", "直径", "哪一段", "原文", "出处", "出自", "来源", "资料", "来源在哪", "在哪", "哪里", "证据", "教学",
    "本身", "那个", "这些", "那些", "这两项", "两者", "它们", "上一轮", "上轮", "刚才", "那么", "那", "先", "再",
    "然后", "而", "但", "并", "又", "也", "两个", "两项", "是", "有", "的", "吗", "呢", "吧", "一下", "人",
    "受到", "影响", "关系", "有关", "关联", "因为", "所以", "情况",
)
_PUBLIC_TOKENS = re.compile(
    "|".join(re.escape(word) for word in sorted(set(PUBLIC_WORDS), key=lambda x: (-len(x), x)))
    + r"|[\s，。！？；、：,.!?;:（）()\-]"
)
_PUBLIC_RELATION = re.compile(
    r"什么|为何|为什么|怎么|如何|哪|定义|症状|征象|区别|差别|区分|比较|关系|机制|原因|来源|出处|原文|尺寸|多大|解释|介绍|讲讲|说说"
)


def public_question(question, references, *, inherited=(), mode):
    """Return a rebuilt public question and its topics, with no copied unknown spans."""
    normalized = unicodedata.normalize("NFKC", question).strip()
    if not normalized or len(normalized) > 220 or private_or_case_question(normalized):
        return None
    normalized = _COURTESY_PREFIX.sub("", normalized)
    pieces = [match.group() for match in _PUBLIC_TOKENS.finditer(normalized)]
    if "".join(pieces) != normalized or not (_PUBLIC_RELATION.search(normalized) or COMPARE.search(normalized)):
        return None
    if references and inherited and any(ref not in inherited for ref in references):
        return None
    labels = list(references or inherited)
    if not labels or any(label not in PUBLIC_LABELS for label in labels):
        return None
    if mode == "qwen" and SOURCE_FOLLOWUP.fullmatch(normalized):
        return None
    prefix = ""
    if mode == "knowledge":
        intent = canonical_learning(normalized, labels, mode=mode, parent_labels=inherited)
        if intent and intent[0] in (PLEURAL_IMAGE_COMPARISON, PNEUMOTHORAX_SIGNS) and "征象" not in normalized:
            prefix = "影像征象："
    neutral = {"我需要知道": "想了解", "我想了解": "想了解", "我想知道": "想知道", "帮我": ""}
    return prefix + "".join(neutral.get(piece, piece) for piece in pieces), labels
