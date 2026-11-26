"""Translate supported learning intents to public labels and fixed outbound prose."""

import re
import unicodedata

from .followup_intent import LATERALITY_QUERY, LOCATION_QUERY, size_intent
from .run_contract import LABELS

EFFUSION_LOCATION = "胸腔积液的液体一般积在哪里？"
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
_SOURCE_CUE = re.compile(r"出自|出处|原文|来源|来自")

_CASE_LOCATION = re.compile(
    r"我(?:的)?(?:身体|身上|积液|胸|肺|片|图)|胸片|影像|[图片]上|"
    r"[左右](?:侧|边|肺)|侧别|范围|上一轮|上轮|刚才|上述|上一项"
)
_ANATOMY_RELATION = re.compile(
    r"肺(?:的)?(?:外面|外部|里|内部)|胸膜腔(?:的)?(?:位置|在哪)|解剖位置|液体(?:的)?(?:位置|部位)"
)


def effusion_location_question(question, references):
    normalized = unicodedata.normalize("NFKC", question).strip()
    return (list(references) == ["E3"] and not private_or_case_question(normalized)
            and not _SOURCE_CUE.search(normalized) and not _CASE_LOCATION.search(normalized)
            and bool(LOCATION_QUERY.search(normalized) or _ANATOMY_RELATION.search(normalized)))


def canonical_learning(question, references, *, mode, parent_labels=()):
    normalized = unicodedata.normalize("NFKC", question).strip()
    if PRIVATE_OR_CASE.search(normalized) or LATERALITY_QUERY.search(normalized):
        return None
    inherited = list(parent_labels)
    if any(ref not in PUBLIC_LABELS for ref in inherited):
        return None
    if references and inherited and any(ref not in inherited for ref in references):
        return None
    if source_followup_question(normalized):
        if not inherited:
            return None
        labels = "、".join(PUBLIC_LABELS[ref] for ref in inherited)
        return f"请核对{labels}上一轮学习回答的公开资料出处。", inherited
    sign_labels = references or inherited
    if not inherited and effusion_location_question(normalized, sign_labels):
        return EFFUSION_LOCATION, sign_labels
    if set(sign_labels) == {"E3", "E4"} and IMAGE_COMPARISON.search(normalized) and COMPARE.search(normalized):
        return PLEURAL_IMAGE_COMPARISON, ["E3", "E4"]
    if sign_labels == ["E4"] and MECHANISM.search(normalized) and BREATHLESSNESS.search(normalized):
        return PNEUMOTHORAX_MECHANISM, sign_labels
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
    return bool(
        PRIVATE_OR_CASE.search(normalized) or LATERALITY_QUERY.search(normalized)
        or size_intent(normalized) == "image_measurement"
    )


# Rebuild from reviewed whole words. Reject any unrecognized span instead of
# deleting it and potentially changing a negation, qualifier, or private detail.
PUBLIC_WORDS = (
    *PUBLIC_EQUIVALENCE,
    *(alias for names in PUBLIC_TOPIC_ALIASES.values() for alias in names),
    "心脏", "心影", "轮廓", "本体", "实际", "真正", "真的", "变大", "增大", "扩大", "偏大",
    "看到", "看起来", "显得", "投照", "投影", "影像上", "胸部", "就", "也就是",
    "这种", "这类", "这方面", "这两种", "分别是",
    "胸腔积液", "胸膜腔积液", "肺不张", "心影增大", "积液", "气胸", "肺肿块", "肿块", "E1", "E2", "E3", "E4", "E5",
    "请问", "请", "想知道", "想了解", "我需要知道", "我想了解", "我想知道", "能不能", "能否", "能", "可以", "帮我", "说说", "讲讲",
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
_EFFUSION_LOCATION_WORDS = (
    "液体", "身体", "人体", "位置", "部位", "地方", "哪个", "在哪个", "哪儿", "哪里", "何处", "一层",
    "积在", "积存", "积聚", "聚在", "聚集", "堆积", "解剖", "肺", "胸壁", "之间",
    "外面", "外部", "内部", "胸腔内壁", "两层",
)


def _reviewed_tokens(words):
    return re.compile(
        "|".join(re.escape(word) for word in sorted(set(words), key=lambda x: (-len(x), x)))
        + r"|[\s，。！？；、：,.!?;:（）()\-]"
    )


_PUBLIC_TOKENS = _reviewed_tokens(PUBLIC_WORDS)
_EFFUSION_LOCATION_TOKENS = _reviewed_tokens((*PUBLIC_WORDS, *_EFFUSION_LOCATION_WORDS))
_SOURCE_TOKENS = _reviewed_tokens((
    *PUBLIC_LABELS.values(),
    *(alias for names in PUBLIC_TOPIC_ALIASES.values() for alias in names),
    "胸膜腔积液", "积液",
    "这段", "这条", "这句", "这个", "那段", "那句", "上述", "上一轮", "上轮", "刚才", "它的",
    "这些", "那些", "答案", "回答", "症状", "位置", "解剖", "解剖位置", "说法", "说明", "解释", "关于",
    "资料", "文献", "参考资料", "参考文献", "原文", "出处", "资料来源", "来源", "出自", "来自",
    "哪篇", "哪一篇", "哪段", "哪一段", "哪节", "哪一节", "篇", "段", "文章", "论文", "原文段落",
    "哪", "在", "在哪", "在哪里", "在哪儿", "哪里", "哪儿", "何处", "什么", "是什么", "什么地方", "哪一个",
    "请问", "请", "可以", "能", "能否", "能不能", "看看", "查看", "看", "给我", "告诉我", "说说", "核对",
    "的", "是", "为", "和", "或", "以及", "那", "吗", "呢",
))
_PUBLIC_RELATION = re.compile(
    r"什么|为何|为什么|怎么|如何|哪|定义|症状|征象|区别|差别|区分|比较|关系|机制|原因|来源|出处|原文|尺寸|多大|解释|介绍|讲讲|说说"
)


def source_followup_question(question):
    normalized = _COURTESY_PREFIX.sub("", unicodedata.normalize("NFKC", question).strip())
    if not _SOURCE_CUE.search(normalized) or private_or_case_question(normalized):
        return False
    return "".join(_SOURCE_TOKENS.findall(normalized)) == normalized


def public_question(question, references, *, inherited=(), mode):
    """Return a rebuilt public question and its topics, with no copied unknown spans."""
    normalized = unicodedata.normalize("NFKC", question).strip()
    if not normalized or len(normalized) > 220 or private_or_case_question(normalized):
        return None
    normalized = _COURTESY_PREFIX.sub("", normalized)
    source = source_followup_question(normalized)
    if _SOURCE_CUE.search(normalized) and (not source or mode != "knowledge" or not inherited):
        return None
    anatomy = effusion_location_question(normalized, references)
    tokens = _SOURCE_TOKENS if source else _EFFUSION_LOCATION_TOKENS if anatomy else _PUBLIC_TOKENS
    pieces = [match.group() for match in tokens.finditer(normalized)]
    if "".join(pieces) != normalized or not (source or anatomy or _PUBLIC_RELATION.search(normalized) or COMPARE.search(normalized)):
        return None
    if references and inherited and any(ref not in inherited for ref in references):
        return None
    labels = list(references or inherited)
    if not labels or any(label not in PUBLIC_LABELS for label in labels):
        return None
    prefix = ""
    if mode == "knowledge":
        intent = canonical_learning(normalized, labels, mode=mode, parent_labels=inherited)
        if intent and intent[0] in (PLEURAL_IMAGE_COMPARISON, PNEUMOTHORAX_SIGNS) and "征象" not in normalized:
            prefix = "影像征象："
    neutral = {"我需要知道": "想了解", "我想了解": "想了解", "我想知道": "想知道", "帮我": ""}
    return prefix + "".join(neutral.get(piece, piece) for piece in pieces), labels


_IMAGE_SCORE_REQUEST = re.compile(
    r"(?:请问)?\s*(?:这张(?:图|片)|本图|本次运行)的?\s*"
    r"(?P<topic>E[1-5]|肺不张|心影增大|胸腔积液|积液|气胸|肿块)\s*的?\s*"
    r"(?:模型)?分数(?:是多少|是什么|多少)?(?:[、，,]?\s*(?:和|及|以及)\s*(?:模型)?来源(?:是什么)?)?[？?。]*",
    re.IGNORECASE,
)
_REFERENTIAL_DEFINITION = re.compile(r"(?:那|那么)?(?:它|这项|这个)(?:是)?(?:什么意思|是什么意思|是什么)[？?。]*")


def public_image_score_question(question, references):
    if len(references) != 1 or not _IMAGE_SCORE_REQUEST.fullmatch(unicodedata.normalize("NFKC", question).strip()):
        return None
    reference = references[0]
    return f"本图 {reference} 的模型分数是多少？", [reference]


def public_context_required(question):
    normalized = unicodedata.normalize("NFKC", question).strip()
    return source_followup_question(normalized) or bool(_REFERENTIAL_DEFINITION.fullmatch(normalized))


def complete_public_question(question, references, *, mode, previous_labels=(), previous_question=None):
    """Complete a public teaching question without sending private history or a parent ID."""
    normalized = unicodedata.normalize("NFKC", question).strip()
    if mode == "knowledge" and source_followup_question(normalized):
        if not previous_question or len(previous_labels) != 1 or (references and list(references) != list(previous_labels)):
            return None
        if (SYMPTOM_WORDS.search(normalized) and not SYMPTOM_WORDS.search(previous_question)
                or re.search(r"位置|解剖", normalized) and not effusion_location_question(previous_question, previous_labels)
                or MECHANISM.search(normalized) and not MECHANISM.search(previous_question)):
            return None
        if previous := public_question(previous_question, list(previous_labels), mode=mode):
            return previous
        if public_image_score_question(previous_question, previous_labels):
            topic = PUBLIC_LABELS[previous_labels[0]]
            return public_question(f"{topic}是什么意思？", list(previous_labels), mode=mode)
        return None
    if not references and _REFERENTIAL_DEFINITION.fullmatch(normalized):
        if len(previous_labels) != 1 or previous_labels[0] not in PUBLIC_LABELS:
            return None
        reference = previous_labels[0]
        return public_question(f"{PUBLIC_LABELS[reference]}是什么意思？", [reference], mode=mode)
    return public_question(question, references, mode=mode)
