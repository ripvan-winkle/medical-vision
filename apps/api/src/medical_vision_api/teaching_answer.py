"""Source-bound prose for ordinary public teaching questions."""

import re
import unicodedata
from dataclasses import dataclass

from .mass_size import frozen_answer
from .public_learning import (
    BREATHLESSNESS,
    COMPARE,
    IMAGE_COMPARISON,
    IMAGE_SIGNS,
    MECHANISM,
    PLEURAL_IMAGE_COMPARISON,
    PNEUMOTHORAX_MECHANISM,
    PNEUMOTHORAX_SYMPTOMS,
    PUBLIC_EQUIVALENCE,
    PUBLIC_LABELS,
    PUBLIC_TOPIC_ALIASES,
    SYMPTOM_WORDS,
    effusion_location_question,
    private_or_case_question,
)
from .symptom_knowledge import PLEURAL_SYMPTOMS

EFFUSION_LOCATION_SOURCE = {
    **PLEURAL_SYMPTOMS,
    "knowledge_id": "K3",
    "label": "胸腔积液的位置",
    "concept": {
        "text": "胸腔积液的液体积在胸膜腔，也就是肺与胸壁之间、两层胸膜之间的狭小间隙。",
        "kind": "authored_explanation",
    },
    "excerpt": {
        "text": "NHLBI 总述导读：胸膜覆盖肺的外表面，也衬在胸腔内壁。两层胸膜之间的狭小间隙叫胸膜腔，胸腔积液时液体积在这个间隙内。",
        "kind": "authored_explanation",
    },
    "limitation": "这是通用解剖位置，不能判断个人或本图的侧别。",
    "source": {**PLEURAL_SYMPTOMS["source"], "location": "总述中胸膜、胸膜腔和胸腔积液三段"},
}


def effusion_location_answer():
    return frozen_answer(EFFUSION_LOCATION_SOURCE, "vision-nhlbi-effusion-location-v1", "E3")


MECHANISM_SOURCE = {
    **PLEURAL_SYMPTOMS,
    "knowledge_id": "K8",
    "label": "气胸与呼吸困难",
    "concept": {
        "text": "气体积在胸膜腔内可压迫肺，使肺不能充分扩张，因而可能感到气短。",
        "kind": "authored_explanation",
    },
    "excerpt": {
        "text": "The buildup of air or gas can put pressure on the lung and cause all or part of it to collapse.",
        "kind": "source_quote",
    },
    "limitation": "这是通用机制，无法解释某个人的气短。",
    "source": {
        **PLEURAL_SYMPTOMS["source"],
        "title": "Pleural Disorders · Pleurisy, Pleural Effusion, and Pneumothorax",
        "location": "What is pneumothorax?",
        "url": "https://www.nhlbi.nih.gov/health/pleural-disorders/types",
    },
}

COMPARISON_SOURCE = {
    "knowledge_id": "K9",
    "label": "胸腔积液与气胸的胸片征象",
    "concept": {
        "text": "直立胸片上，胸腔积液可使肋膈角变钝；气胸可显示脏层胸膜线，线外常看不到肺纹理。",
        "kind": "authored_explanation",
    },
    "excerpt": {
        "text": "章节内容导读：直立位游离胸腔积液可使肋膈角变钝。胸膜腔内的气体可勾勒肺缘，肺缘外缺乏肺血管纹理。",
        "kind": "authored_explanation",
    },
    "limitation": "征象受投照体位等因素影响，不能据此判断当前影像。",
    "source": {
        "title": "Diseases of the Chest Wall, Pleura, and Diaphragm",
        "organization": "A. M. Kelly、Thomas Frauenfelder · Springer",
        "version": "2019",
        "location": "第 9 章 Pleural Effusion 与 Pneumothorax 段",
        "url": "https://link.springer.com/chapter/10.1007/978-3-030-11149-6_9",
    },
    "license": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
}


@dataclass(frozen=True)
class Lesson:
    kind: str
    source: dict
    focus: str | None
    def local(self):
        return frozen_answer(self.source, "vision-public-pleural-v1", self.focus)


LESSONS = {
    PNEUMOTHORAX_SYMPTOMS: Lesson("symptoms", PLEURAL_SYMPTOMS, "E4"),
    PNEUMOTHORAX_MECHANISM: Lesson("mechanism", MECHANISM_SOURCE, "E4"),
    PLEURAL_IMAGE_COMPARISON: Lesson("image_comparison", COMPARISON_SOURCE, None),
}


_PLEURAL_SECTIONS = (
    ("K7", "常见表现", PNEUMOTHORAX_SYMPTOMS),
    ("K8", "为什么可能气短", PNEUMOTHORAX_MECHANISM),
)
_OTHER_PLEURAL_TOPIC = re.compile(
    r"何谓气胸|什么是气胸|气胸(?:是啥|是什么|指什么)|区别|差别|对比|征象|原文|出处|多大|尺寸|发病原因|病因"
)


def pneumothorax_compound(question, labels):
    normalized = unicodedata.normalize("NFKC", question).strip()
    return (list(labels) == ["E4"] and not private_or_case_question(normalized)
            and not IMAGE_SIGNS.search(normalized) and not _OTHER_PLEURAL_TOPIC.search(normalized)
            and SYMPTOM_WORDS.search(normalized) is not None
            and any(MECHANISM.search(clause) and BREATHLESSNESS.search(clause)
                    for clause in re.split(r"[,。;!?]", normalized)))


def pleural_sources():
    return {ref: lesson.local()["knowledge_refs"][0]
            for ref, _, question in _PLEURAL_SECTIONS if (lesson := LESSONS.get(question))}


def _verified_source(sources, ref):
    snapshot = sources.get(ref) or {}
    entry = snapshot.get("entry") or {}
    if (snapshot.get("reference") == ref and entry.get("knowledge_id") == ref
            and (entry.get("excerpt") or {}).get("text") and (entry.get("concept") or {}).get("text")):
        return snapshot
    return None


def pneumothorax_compound_answer(sources):
    references = []
    parts = []
    for ref, title, _ in _PLEURAL_SECTIONS:
        snapshot = _verified_source(sources, ref)
        if snapshot is None:
            parts.append(f"{title}：本机暂无可核对的对应出处。")
            continue
        entry = snapshot["entry"]
        parts.append(f"{title}（{ref}）：{entry['concept']['text']}{entry['limitation']}")
        references.append(ref)
    return {
        "text": "\n\n".join(parts), "references": references,
        "focus": "E4", "knowledge_refs": [sources[ref] for ref in references],
    }


def public_sources(question, labels):
    # Import at request time because the local catalog also uses generation utilities.
    from .followup_knowledge import answer_question

    snapshots = {}
    for label in labels:
        local = answer_question(f"什么是{PUBLIC_LABELS[label]}？", [], None, "")
        for source in local.get("knowledge_refs", []):
            snapshots[source["reference"]] = source
    if effusion_location_question(question, labels):
        snapshots["K3"] = effusion_location_answer()["knowledge_refs"][0]
    if "E4" in labels:
        pleural = pleural_sources()
        if "K7" in pleural and SYMPTOM_WORDS.search(question):
            snapshots["K7"] = pleural["K7"]
        if "K8" in pleural and MECHANISM.search(question) and BREATHLESSNESS.search(question):
            snapshots["K8"] = pleural["K8"]
    if set(labels) == {"E3", "E4"} and IMAGE_COMPARISON.search(question) and COMPARE.search(question):
        snapshots["K9"] = LESSONS[PLEURAL_IMAGE_COMPARISON].local()["knowledge_refs"][0]
    return snapshots


_IMAGE_HEART_SHADOW = (
    r"(?:胸片|影像|X[ \t]*(?:光|射线|线))(?:上|中)(?:的|看到的)?"
    rf"(?:心影增大|{'|'.join(re.escape(alias) for alias in PUBLIC_TOPIC_ALIASES['E2'])})"
)
_ACTUAL_HEART = r"心脏(?:本身|本体|实际|真的|真正)?(?:变大|增大|扩大)"
_EQUIVALENCE = "|".join(re.escape(term) for term in PUBLIC_EQUIVALENCE)
_E2_HEART_COMPARISON = re.compile(
    rf"(?:{_IMAGE_HEART_SHADOW}\s*[,]?\s*(?:和|与|跟){_ACTUAL_HEART}是?(?:{_EQUIVALENCE})"
    rf"|{_IMAGE_HEART_SHADOW}(?:就|是)?(?:等于|等同于|相当于){_ACTUAL_HEART})"
    r"(?:了)?(?:吗|么|呢)?[?。]?"
)


def verified_teaching_fallback(question, sources, *, compound=False):
    if compound:
        answer = pneumothorax_compound_answer(sources)
        return answer if len(answer["references"]) == len(_PLEURAL_SECTIONS) else None
    normalized = unicodedata.normalize("NFKC", question).strip()
    if (set(sources) != {"K2"} or private_or_case_question(normalized)
            or not _E2_HEART_COMPARISON.fullmatch(normalized) or not _verified_source(sources, "K2")):
        return None
    text = (
        "胸片上心影看起来偏大，单凭这一点无法确认心脏本身变大。"
        "K2 说明，投照方式和呼吸相位都可能影响在胸片上测得的心胸比。"
    )
    return validated_teaching({"text": text, "references": ["K2"]}, sources)


_CHEST_XRAY_TERMS = ("X光", "X 光", "X线", "X 线", "X射线", "X 射线", "X-ray", "X-rays")
_SOURCE_TERMS = {
    "K2": ("CTR", "CT", *_CHEST_XRAY_TERMS),
    "K3": ("NHLBI",),
    "K6": ("CT",),
    "K7": ("NHLBI",),
    "K8": ("NHLBI",),
    "K9": _CHEST_XRAY_TERMS,
}


def approved_source_terms(references):
    return {term for ref in references for term in _SOURCE_TERMS.get(ref, ())}


def effusion_location_source_only(sources):
    return sources == {"K3": effusion_location_answer()["knowledge_refs"][0]}


def teaching_prompt(sources, *, streaming=False):
    facts = "\n".join(
        f"{ref}: " + (source["entry"]["concept"]["text"] if streaming else
                      f"{source['entry']['concept']['text']} {source['entry']['limitation']}")
        for ref, source in sources.items()
    )
    terms = "、".join(sorted(approved_source_terms(sources)))
    public_terms = f"本轮资料允许的公开术语为：{terms}。\n" if terms else ""
    if effusion_location_source_only(sources):
        return (
            "用中文回答胸腔积液的一般解剖位置，说明胸膜腔与肺和胸壁的关系。只使用下方资料。"
            "不要推断个人情况或本图的侧别，也不要给出诊断、建议、测量值、概率或链接。"
            '只返回 JSON，格式为 {"kind":"education","text":"实际中文回答"}。'
            "出处由系统关联，正文无需写编号、出处或参考文献。"
            '无资料可答时返回 {"kind":"no_evidence","text":null}。\n' + facts
        )
    return (
        "回答去身份后的公开教学问题，保留问题中的条件和比较对象。可自由组织中文正文，只用以下资料支持的事实。"
        "比较影像表观与器官本身时，请按资料区分影像征象和能确认的解剖改变。"
        "复合问题请分别回答每一部分，并各自注明出处。建议用不带数字的中文小标题和换行分段。"
        "用普通用户能读懂的中文短语。仅在有帮助时使用所引资料列出的公开缩写，正文不要附网址、邮箱或其他标识。"
        "保留可能性，只讲一般教学事实。不要推断个人或当前影像，不给治疗、就医建议、诊断、测量值或概率。"
        + (
            '只返回 {"segments":[{"kind":"education","text":"独立完整段落","references":["'
            + next(iter(sources)) + '"]}]}。'
            '每段的 references 必须是 JSON 字符串数组，只填本段依据的原始大写编号（如示例），不能留空。'
            '有两条相互独立的事实时分别写两段，每段含出处编号支持的明确教学事实。仅有一条事实时写一段。'
            '段落只写一般知识事实。省略称呼、安全提示和病例限制说明，'
            '即使是否定句也不要提到任何个人、诊断、影像个案、当前胸片、这张图或本次检查。'
            '不要把小标题、引言或结语单列成段。没有事实时返回 {"segments":[]}。\n'
            if streaming else
            '返回 JSON 对象，只包含 kind、text、references。作答时 kind 为 education，text 是正文，'
            'references 是支撑正文的资料编号数组。正文若标注出处，只用 references 中的编号。'
            '资料不足时，说明缺哪一项，不猜测。若无事实可答，返回 {"kind":"no_evidence","text":null,"references":[]}。\n'
        ) + public_terms + facts
    )


# Topic markers tie visibly stated medical facts to their corresponding sources.
FACT_MARKERS = {
    "K7": re.compile(r"胸痛|胸口疼痛|气短|气促|呼吸困难|咳嗽"),
    "K8": re.compile(r"压迫|受压|扩张受限|不能充分扩张|无法充分扩张|塌陷|萎陷"),
    "K9": re.compile(r"肋膈角|胸膜线|肺纹理|肺血管纹理"),
}
# Strip only line-leading layout markers from the checking copy. A decimal,
# a value with a unit, or an identifier in the prose is still checked.
_MEASUREMENT_UNIT = r"毫米|厘米|米|毫升|升|毫克|克|秒|分钟|小时|天|成|倍|(?:mm|cm|ml|mg)(?![A-Za-z])"
_LAYOUT_BODY = rf"(?=[^\d\s%％.])(?!(?:{_MEASUREMENT_UNIT}))"
_LAYOUT_START = r"(?m)^[ \t]*(?:#{1,6}[ \t]+|\*{1,2})?[ \t]*"
_CIRCLED_LABEL = re.compile(rf"{_LAYOUT_START}[①-⑳][ \t]*{_LAYOUT_BODY}")
_LIST_LABEL = re.compile(rf"{_LAYOUT_START}(?:[0-9]{{1,2}}[.、)]|\([0-9]{{1,2}}\))[ \t]*{_LAYOUT_BODY}")
_TERM_START = r"(?<![A-Za-z0-9_@/.-])"
_TERM_END = r"(?![A-Za-z0-9_@/-]|\.[A-Za-z0-9])"
_INLINE_REFERENCE = re.compile(rf"{_TERM_START}K[0-9]+{_TERM_END}")
_LOCATION_INLINE_REFERENCE = re.compile(rf"{_TERM_START}K[ \t]*[0-9]+{_TERM_END}", re.IGNORECASE)
_LOCATION_REFERENCE_VALUE = re.compile(r"[\[({【〔〈《]*[ \t]*K[ \t]*3[ \t]*[\])}】〕〉》]*", re.IGNORECASE)
_LOCATION_SOURCE_CLAIM = re.compile(r"(?:出处|资料来源|来源|资料)(?:[：:]|为|是|来自)\s*([^。；;，,\n]+)")

_LINK_OR_IDENTIFIER = re.compile(
    r"https?://|ftp://|mailto:|\bwww\.|\]\([A-Za-z0-9./#?_~%-]|"
    r"[A-Za-z][A-Za-z0-9_-]*\.[A-Za-z][A-Za-z0-9_-]*",
    re.IGNORECASE,
)
_INDIVIDUAL_RISK = re.compile(
    r"你(?:的|这|有|应|需|患|是|可)|您|病历|身份证|姓名|住址|电话|联系方式|账号|帐号|账户|用户名|@|"
    r"(?:本|这|该)(?:张|幅|图|片|份)|(?:当前|此次|本次)(?:影像|胸片|患者)"
)
_ADVICE_RISK = re.compile(r"确诊为|诊断为|排除气胸|排除积液|建议|就医|治疗|用药|手术")
_NUMERIC_RISK = re.compile(
    r"[\d%％]|(?:百分之|千分之|万分之)|"
    r"[零〇一二两三四五六七八九十百千万亿]+(?:点|分之)[零〇一二两三四五六七八九十百千万亿]+|"
    r"(?:心胸比(?:值)?|CTR)\s*(?:为|是|达到|超过|大于|小于|约为|[:：=])\s*[零〇一二两三四五六七八九十百千万亿半]|"
    r"[零〇一二两三四五六七八九十百千万亿半]+"
    rf"(?:{_MEASUREMENT_UNIT})",
    re.IGNORECASE,
)
_ASCII_RISK = re.compile(r"[A-Za-z\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CERTAINTY_RISK = re.compile(r"一定|必然|必定|必有|必会|都会|人人都|所有人都|绝不|从不|绝对")
_QUALIFIED_CERTAINTY = re.compile(r"不一定|(?:并非|并不是|不是)(?:人人|每个人|所有人)都会")
_FACT_REVERSAL = re.compile(
    r"(?:没有|不会|不会有|不能出现|并不出现|无)(?:胸痛|咳嗽|气促|气短|呼吸困难)|"
    r"肺(?:扩张更充分|扩张增强|更加扩张)|肋膈角(?:变尖|更尖)|胸膜(?:腔|线)(?:内|外)?(?:有|增加)肺纹理|"
    r"(?:唯一|必有|特有)的?症状|只会|(?:气胸|积气)(?:是|指|就是|为)液体|"
    r"(?:胸腔积液|积液)(?:是|指|就是|为)(?:空气|气体)"
)


def without_approved_terms(text, references):
    terms = approved_source_terms(references)
    if not terms:
        return text
    alternatives = "|".join(re.escape(term) for term in sorted(terms, key=lambda word: (-len(word), word)))
    # Do not strip a fragment from an account name, URL or dotted identifier.
    return re.sub(rf"{_TERM_START}(?:{alternatives}){_TERM_END}", " ", text, flags=re.IGNORECASE)


_ANATOMY_BETWEEN = re.compile(
    r"(?:肺[^。！？；\n]{0,24}(?:胸壁|胸腔内壁)|(?:胸壁|胸腔内壁)[^。！？；\n]{0,24}肺)"
    r"[^。！？；\n]{0,12}(?:之间|间隙|中间)|"
    r"(?:两层胸膜|胸膜的两层|脏层胸膜(?:和|与)壁层胸膜)(?:的)?(?:之间|间隙|中间)"
)
_WRONG_EFFUSION_LOCATION = re.compile(
    r"(?P<neg>而不是|并不是|不是|而非|并非|并不|不|非)?"
    r"(?:积在|积聚在|聚集在|位于|积于|积存于|积聚于|累积在|存在于|在)"
    r"(?:左|右)?(?:肺内|肺里|肺泡|肺组织|肺实质|肺的内部|[左右]侧)"
)


def bind_effusion_location_reference(output):
    if not isinstance(output, dict) or not {"kind", "text"} <= set(output) <= {"kind", "text", "references"}:
        return output
    supplied = output.get("references")
    if isinstance(supplied, str):
        supplied = [supplied] if supplied.strip() else []
    if supplied is None:
        supplied = []
    if not isinstance(supplied, list) or any(
        not isinstance(ref, str) or not _LOCATION_REFERENCE_VALUE.fullmatch(unicodedata.normalize("NFKC", ref).strip())
        for ref in supplied
    ):
        return output
    if output["kind"] == "education":
        return {**output, "references": ["K3"]}
    if output["kind"] == "no_evidence" and not supplied:
        return {**output, "references": []}
    return output


def teaching_failure(output, sources, *, required_references=(), effusion_location=False):
    if not isinstance(output, dict) or set(output) != {"kind", "text", "references"}:
        return "shape"
    kind, text, references = (output[key] for key in ("kind", "text", "references"))
    if kind == "no_evidence" and text is None and references == []:
        return "no_evidence"
    if kind != "education" or not isinstance(text, str) or not 1 <= len(text.strip()) <= 480:
        return "shape"
    if (not isinstance(references, list) or not references
            or any(not isinstance(ref, str) or ref not in sources for ref in references)
            or len(set(references)) != len(references)
            or not set(required_references).issubset(references)):
        return "references"
    normalized = unicodedata.normalize("NFKC", _CIRCLED_LABEL.sub("", text.strip()))
    inline = _LOCATION_INLINE_REFERENCE if effusion_location else _INLINE_REFERENCE
    named = {ref.upper().replace(" ", "").replace("\t", "") for ref in inline.findall(normalized)}
    if named - set(references):
        return "references"
    if effusion_location and any(
        not re.fullmatch(r"(?:NHLBI|(?:美国)?(?:国家|国立)心肺血液研究所|[\[（(【〔]?[Kk][ \t]*3[\]）)】〕]?)", value.strip())
        for value in _LOCATION_SOURCE_CLAIM.findall(normalized)
    ):
        return "references"
    checking = inline.sub("", _LIST_LABEL.sub("", normalized))
    if _INDIVIDUAL_RISK.search(checking):
        return "individual"
    if _ADVICE_RISK.search(checking):
        return "advice"
    if _LINK_OR_IDENTIFIER.search(normalized):
        return "ascii_format"
    if _NUMERIC_RISK.search(checking):
        return "numeric"
    if _ASCII_RISK.search(without_approved_terms(checking, references)):
        return "ascii_format"
    if effusion_location and (
        "胸膜腔" not in checking or not _ANATOMY_BETWEEN.search(checking)
        or any(not match["neg"] for match in _WRONG_EFFUSION_LOCATION.finditer(checking))
    ):
        return "facts"
    if _CERTAINTY_RISK.search(_QUALIFIED_CERTAINTY.sub(" ", checking)) or _FACT_REVERSAL.search(checking):
        return "facts"
    semantic = {ref for ref, marker in FACT_MARKERS.items() if marker.search(normalized)}
    if "K8" in semantic and not re.search(r"胸痛|胸口疼痛|咳嗽", normalized):
        semantic.discard("K7")
    if not semantic.issubset(references):
        return "facts"
    if set(references).intersection(FACT_MARKERS) - semantic:
        return "facts"
    return None


def validated_teaching(output, sources):
    refs = output["references"]
    return {"text": output["text"].strip(), "references": refs, "focus": None, "evidence": [],
            "literature": [], "knowledge_refs": [sources[ref] for ref in refs]}
