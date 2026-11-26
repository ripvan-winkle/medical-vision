"""Bound research generation. Ordinary assembly installs no adapters or grants."""

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from threading import Lock
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from sqlalchemy import text

from .daily_knowledge_access import dependencies_readable
from .explainer import ExplainerConfig, ExplainerError, validate_url
from .followup_intent import mass_size_requested
from .followup_stream import wake_subscribers, write_preview
from .mass_size import mass_size_answer
from .public_learning import effusion_location_question
from .run_contract import LABELS, evidence_items, prose_sentences
from .teaching_answer import (
    bind_effusion_location_reference,
    effusion_location_source_only,
    pneumothorax_compound,
    public_sources,
    teaching_failure,
    teaching_prompt,
    validated_teaching,
    verified_teaching_fallback,
)
from .v27_answer_guidance import NUMBER, score_display
from .vision_knowledge import KnowledgeClient

Mode = Literal["local", "qwen", "knowledge"]
FIVE_LABEL_CONTRACT = "five-label-v1"

QWEN_PROSE_RULES = (
    "text 用 1–3 句中文，每句写支持它的 E 编号，或另写一句纯研究限制，"
    "例如「该读数未经校准，仅供研究。」。"
    "同一句只写一个分数，首选四位小数。同一十进制值可省略或补齐尾随零，禁止百分数。"
    "只写本次 Evidence 可核的分数和限制。禁止排名或用排序解释结果，"
    "只使用给定的未校准研究限制，不要推断其它校准状态、真实世界验证、参考区间、性能或泛化能力。"
    "禁止诊断、部位、严重度、患病概率和治疗建议。"
)
OVERVIEW_EXAMPLE = json.dumps({
    "evidence": evidence_items([0.125, None, 0.625, 0.25, None]),
    "highlights": ["E3"],
    "text": "E3 的本次模型分数为 0.6250。该读数未经校准，仅供研究。",
}, ensure_ascii=False, separators=(",", ":"))
FOLLOWUP_EXAMPLE = json.dumps({
    "kind": "scores", "references": ["E3"], "literature": [],
    "text": "E3 对应积液，本次模型分数为 0.6250。该读数未经校准，仅供研究。",
}, ensure_ascii=False, separators=(",", ":"))
FOLLOWUP_LIMITATION_EXAMPLE = json.dumps({
    "kind": "limitations", "references": ["E4"], "literature": [],
    "text": "E4 的分数只表示研究模型对该标签的响应。该读数未经校准，不是患病概率。",
}, ensure_ascii=False, separators=(",", ":"))
OVERVIEW_PROMPT = (
    "仅按五项 Evidence 组织研究说明，返回 JSON：evidence 原样复写全部五项，"
    "highlights 从有值的引用中选择最多两项供阅读；text 是中文短说明，最多 480 字。"
    "highlights 的每个 E 编号都必须在正文中出现。"
    + QWEN_PROSE_RULES + "以下 JSON 仅示例，应用本次输入重新填写：" + OVERVIEW_EXAMPLE
)
FOLLOWUP_PROMPT = (
    "返回 JSON，字段 kind、references、literature、text。kind 只能为 scores、limitations 或 no_basis。"
    "references 只使用当前 Evidence 中的编号，literature 固定为空数组，text 最多 480 字。"
    "limitations 必须在 references 和正文写明支持它的 E 编号。"
    "若续问指向上一轮的某项读数，只围绕该项回答。"
    "如果问为什么分数不是患病概率，使用 limitations，解释未校准的模型响应含义，"
    "无需重报分数或列举其他项，也不要为此补充证据未提供的原因。"
    "确无可核资料或无法回答时使用 no_basis，references 和 literature 均为空。"
    + QWEN_PROSE_RULES + "以下 JSON 仅示例，应用本次输入重新填写。读取分数：" + FOLLOWUP_EXAMPLE
    + "解释分数限制：" + FOLLOWUP_LIMITATION_EXAMPLE
)
CONCEPT_PROMPT = (
    "回答胸片学习中的通用术语。仅返回 JSON，字段 kind、concepts、literature。literature 必须为空数组。"
    "kind 为 concepts 时，concepts 为数组，每项只有 reference、text 两字段。"
    "按 Evidence 所列顺序解释每个对应术语，使用相应 E 编号作为 reference。"
    "text 每项给一条简短中文通用定义，不写 E 编号、分数、引文、数据、用药或治疗，"
    "不判断某张影像、某位患者的部位、侧别、表现或诊断。混合提问中只写术语，Vision 会单独给本图数值。"
    "如果资料范围与你理解的术语不对应，或不能确定定义，返回 "
    '{"kind":"no_basis","concepts":[],"literature":[]}。'
)
MASS_CONCEPT_PROMPT = CONCEPT_PROMPT + (
    "本轮只问肺部影像中的肿块定义。用一句简洁的通用术语定义，并且不包含尺寸。"
    "尺寸界限留给专门追问。不要写数值、比较符、计量单位或任何一张图上的发现。"
    '示例 JSON：{"kind":"concepts","concepts":[{"reference":"E5","text":"肺部肿块指肺部的局限性异常阴影。"}],"literature":[]}。'
)
TERM_SIZE_PROMPT = (
    "回答肺部影像术语中的肿块尺寸界限。Evidence 只用于定位术语。"
    "仅返回 JSON，字段固定为 kind、reference、comparator、value、unit、scope。"
    "kind 固定为 term_size，reference 固定为 E5，scope 固定为 pulmonary-imaging-terminology。"
    "comparator 用 ASCII 严格比较符，value 为数字，unit 是 cm 或 mm。"
    "不确定时返回 {\"kind\":\"no_basis\"}。不提供分数、影像测量、疾病判断或书目。"
)
TERM_WORDS = re.compile(r"什么是|是什么|是什么意思|什么意思|是啥|叫啥|怎么回事|怎么区分|如何区分|何谓|指什么|指的是什么|怎么定义|定义|术语|概念|含义|区别|差别")
SCORE_WORDS = re.compile(r"分数|数值|读数|原值|概率|模型响应")
SCORE_MEANING = re.compile(
    r"(?:分数|数值|读数|原值|概率|模型响应)(?:的)?"
    r"(?:(?:含义|概念|定义|区别|差别)(?:是什么意思|是什么|指什么)?|是什么意思|是什么|"
    r"指什么|指的是什么|怎么定义|有(?:什么|何)(?:区别|差别))"
)
CLAUSE_BREAK = re.compile(r"[，,。；;？?！!\n]|并(?:且|请|告诉|给出|查看|列出|写出|核对|说明)|同时")
TERM_SCOPE = re.compile(
    r"本图|(?:这|该|此|本)(?:张|幅|个)?(?:影像|胸片)|本次|你(?:的|这张)|您的|患者(?:有|存在|患)|"
    r"用药|处方|手术|治疗|剂量|确诊|诊断为|"
    r"引用|文献|指南|论文|DOI|https?[:/]|[\[\]【】<>]|"
    r"(?:左|右|双)侧|\d|[%‰‱]",
    re.IGNORECASE,
)
MASS_DEFINITION_MEASUREMENT = re.compile(r"毫米|厘米|公分|\b(?:cm|mm)\b", re.IGNORECASE)
QWEN_UNSUPPORTED = re.compile(
    r"排序|排名|位列|最高|最低|最强|最弱|居首|名次|位居|高于|低于|"
    r"第[一二三四五六七八九十\d]+(?:位|名|高|低|强|弱)|"
    r"真实世界|参考区间|参考范围|验证|临床校准|已校准|"
    r"模型状态|模型性能|准确率|灵敏度|特异度|泛化|可靠性|稳定性|[%‰‱]"
)
QWEN_LIMIT_CLAUSE = (
    r"(?:(?:本次|这次|该值|该读数|该分数|该数值|此数值|这次读数|数值|分数)?(?:未经校准|未校准)"
    r"|仅供研究(?:参考)?|不能(?:用于|作为)诊断|不能用于确诊|不是患病概率|(?:材料|证据)不足)"
)
QWEN_LIMIT_ONLY = re.compile(rf"{QWEN_LIMIT_CLAUSE}(?:\s*[,、]\s*{QWEN_LIMIT_CLAUSE})*")
DECIMAL_SCORE = re.compile(r"[01](?:\.[0-9]+)?")
CLINICAL_ASSERTION = re.compile(
    r"(?:发现|检出|提示|考虑|证实|可见|存在|伴有|排除了|诊断为|确诊为|未见|没有|疑似|可能有)"
    r"[\s：:、]*(?:明显)?(?:肺不张|心影增大|积液|气胸|肿块)"
    r"|(?:左侧|右侧|双侧|左肺|右肺)(?:见|有|存在|可见)"
    r"|(?:百分之|千分之|万分之)[零〇一二三四五六七八九十百千万两0-9]"
)


class RejectionDetail(StrEnum):
    PROVIDER_BODY_SIZE = "provider_body_size"
    PROVIDER_ENVELOPE_JSON = "provider_envelope_json"
    PROVIDER_ENVELOPE_SHAPE = "provider_envelope_shape"
    PROVIDER_FINISH = "provider_finish"
    PROVIDER_CONTENT_JSON = "provider_content_json"
    CONCEPT_SHAPE = "concept_shape"
    CONCEPT_TEXT = "concept_text"
    CONCEPT_NUMBER = "concept_number"
    CONCEPT_SCOPE = "concept_scope"
    CONCEPT_CLINICAL = "concept_clinical"
    TEACHING_SHAPE = "teaching_shape"
    TEACHING_REFERENCES = "teaching_references"
    TEACHING_INDIVIDUAL = "teaching_individual"
    TEACHING_ADVICE = "teaching_advice"
    TEACHING_NUMERIC = "teaching_numeric"
    TEACHING_ASCII_FORMAT = "teaching_ascii_format"
    TEACHING_FACTS = "teaching_facts"


class GenerationError(Exception):
    """Only application-owned codes may reach the client."""

    def __init__(self, code: str, *, detail: RejectionDetail | None = None):
        super().__init__(code)
        self.detail = detail


def payload_digest(payload):
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True)
class Grant:
    owner: str
    run: str
    mode: str
    purpose: str
    digest: str
    expires_at: datetime


class GrantBook:
    def __init__(self, grants=()):
        self._grants = list(grants)
        self._lock = Lock()

    def permits(self, owner, run, mode, purpose, digest=None, *, consume=False):
        now = datetime.now(UTC)
        with self._lock:
            for index, grant in enumerate(self._grants):
                if (
                    (grant.owner, grant.run, grant.mode, grant.purpose) == (owner, run, mode, purpose)
                    and grant.expires_at > now
                    and (digest is None or grant.digest == digest)
                ):
                    if consume:
                        self._grants.pop(index)
                    return True
        return False


@dataclass(frozen=True)
class Citation:
    id: str
    title: str
    excerpt: str
    url: str
    version: str
    location: str | None = None

    def __post_init__(self):
        url = urlsplit(self.url)
        if (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", self.id)
            or not self.title.strip() or len(self.title) > 200
            or not self.excerpt.strip() or len(self.excerpt) > 500
            or not self.version.strip() or len(self.version) > 80
            or (self.location is not None and (not self.location.strip() or len(self.location) > 160))
            or len(self.url) > 1000 or url.scheme != "https" or not url.hostname
            or url.username or url.password or url.query or url.fragment
        ):
            raise ValueError("invalid registered citation")

    def snapshot(self):
        return {"id": self.id, "title": self.title, "excerpt": self.excerpt, "url": self.url, "version": self.version,
                **({"location": self.location} if self.location is not None else {})}


class QwenAdapter:
    def __init__(self, config: ExplainerConfig, *, transport: httpx.MockTransport | None = None):
        self.endpoint = validate_url(config.base_url)
        if not re.fullmatch(r"qwen[a-zA-Z0-9.-]{1,63}", config.model) or not config.api_key.strip():
            raise ValueError("invalid Qwen configuration")
        if transport is not None and not isinstance(transport, httpx.MockTransport):
            raise ValueError("isolation requires a mock transport")
        self.config = config
        self.transport = transport

    def __call__(self, purpose, payload, *, concepts=False, term_size=False, sources=None, on_segment=None):
        if purpose == "overview":
            prompt = OVERVIEW_PROMPT
        elif sources is not None:
            prompt = teaching_prompt(sources, streaming=on_segment is not None)
        elif term_size:
            prompt = TERM_SIZE_PROMPT
        elif concepts:
            evidence = payload["evidence"]
            prompt = MASS_CONCEPT_PROMPT if len(evidence) == 1 and evidence[0]["reference"] == "E5" else CONCEPT_PROMPT
        else:
            prompt = FOLLOWUP_PROMPT
        deadline = monotonic() + 12
        with httpx.Client(
            transport=self.transport, timeout=httpx.Timeout(8.0, connect=3.0),
            follow_redirects=False, trust_env=False,
        ) as client, client.stream(
            "POST", self.endpoint, headers={"Authorization": "Bearer " + self.config.api_key},
            json={
                "model": self.config.model, "stream": on_segment is not None, "max_tokens": 480,
                **({"response_format": {"type": "json_object"}} if on_segment is None else {}),
                "enable_thinking": False,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
                ],
            },
        ) as response:
            if response.status_code != 200:
                raise GenerationError("provider_error")
            if on_segment is not None:
                return stream_teaching_reply(response, deadline, on_segment)
            body = bytearray()
            for part in response.iter_bytes():
                if monotonic() > deadline:
                    raise TimeoutError
                body.extend(part)
                if len(body) > 32768:
                    raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_BODY_SIZE)
            return self.decode_reply(body)

    @staticmethod
    def decode_reply(body):
        try:
            envelope = json.loads(body)
        except (TypeError, ValueError):
            raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_ENVELOPE_JSON) from None
        try:
            choice = envelope["choices"][0]
            finish = choice["finish_reason"]
        except (KeyError, IndexError, TypeError):
            raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_ENVELOPE_SHAPE) from None
        if finish != "stop":
            raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_FINISH)
        try:
            content = choice["message"]["content"]
        except (KeyError, TypeError):
            raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_ENVELOPE_SHAPE) from None
        try:
            return json.loads(content)
        except (TypeError, ValueError):
            raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_CONTENT_JSON) from None


def stream_teaching_reply(response, deadline, on_segment):
    raw = ""
    wire_size = 0
    segments = []
    cursor = None
    finished = False
    decoder = json.JSONDecoder()
    try:
        for line in response.iter_lines():
            wire_size += len(line.encode()) + 1
            if monotonic() > deadline:
                raise TimeoutError
            if wire_size > 262144:
                raise ValueError
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            choices = json.loads(data)["choices"]
            if not choices:
                continue
            if len(choices) != 1 or finished:
                raise ValueError
            choice = choices[0]
            reason = choice.get("finish_reason")
            if reason not in (None, "stop"):
                raise ValueError
            finished = reason == "stop"
            part = choice["delta"].get("content")
            if part is not None:
                if not isinstance(part, str):
                    raise ValueError
                raw += part
                if len(raw) > 16384:
                    raise ValueError
            if cursor is None:
                match = re.match(r'^\s*\{\s*"segments"\s*:\s*\[\s*', raw)
                if not match:
                    continue
                cursor = match.end()
            while len(segments) < 3:
                start = cursor
                while start < len(raw) and raw[start].isspace():
                    start += 1
                try:
                    segment, end = decoder.raw_decode(raw, start)
                except json.JSONDecodeError:
                    break
                suffix = raw[end:].lstrip()
                if not suffix or suffix[0] not in ",]":
                    break
                segments.append(segment)
                on_segment(segments)
                cursor = end + len(raw[end:]) - len(suffix) + 1
                if suffix[0] == "]":
                    cursor = len(raw) + 1
                    break
        result = json.loads(raw)
        if not finished or not isinstance(result, dict) or set(result) != {"segments"} or result["segments"] != segments:
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise GenerationError("invalid_output", detail=RejectionDetail.PROVIDER_CONTENT_JSON) from exc
    if not segments:
        return {"kind": "no_evidence", "text": None, "references": []}
    return teaching_segments(segments)


def teaching_segments(segments):
    return {
        "kind": "education",
        "text": "\n\n".join(segment["text"].strip() for segment in segments),
        "references": list(dict.fromkeys(ref for segment in segments for ref in segment["references"])),
    }


@dataclass(frozen=True)
class ApprovedKnowledge:
    """An operator-installed dedicated connector and audited source allowlist."""

    identity: str
    scope: str
    citations: tuple[Citation, ...]
    connect: Callable

    def __post_init__(self):
        if not self.identity.strip() or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", self.scope):
            raise ValueError("dedicated identity and scope required")
        if not self.citations or len({entry.id for entry in self.citations}) != len(self.citations):
            raise ValueError("an explicit source allowlist is required")


@dataclass(frozen=True)
class GenerationServices:
    grants: GrantBook
    qwen: QwenAdapter | None = None
    knowledge: ApprovedKnowledge | None = None
    # An isolated executor is installed only by a controlled application factory.
    isolated: Mapping[str, Callable] | None = None
    isolated_catalog: tuple[Citation, ...] = ()
    isolated_scope: str = "isolated-research"
    five_label_followups: bool = False
    five_label_targets: frozenset[tuple[str, str]] | None = None
    vision_knowledge: KnowledgeClient | None = None
    private_learning_only: bool = False

    def __post_init__(self):
        if self.isolated is not None and (self.qwen is not None or self.knowledge is not None):
            raise ValueError("isolation cannot coexist with a real service")
        if self.isolated and "knowledge" in self.isolated and not self.isolated_catalog:
            raise ValueError("isolated knowledge requires a source allowlist")
        if self.five_label_followups and self.knowledge is not None:
            raise ValueError("the five-label RAG adapter requires a separate verified contract")
        if self.vision_knowledge is not None and (
            not self.five_label_followups or not (self.five_label_targets or self.private_learning_only)
            or self.isolated and "knowledge" in self.isolated
        ):
            raise ValueError("Vision knowledge requires explicitly targeted five-label runs")
        if self.private_learning_only and (self.five_label_targets is not None or self.knowledge is not None):
            raise ValueError("invited learning cannot use legacy Run grants")
        if self.five_label_targets is not None and not self.five_label_followups:
            raise ValueError("target scope requires the five-label composer")

    def five_label_for(self, owner, run):
        if self.private_learning_only:
            return self.grants.allows(owner)
        return self.five_label_followups and (
            self.five_label_targets is None or (str(owner), str(run)) in self.five_label_targets
        )

    def configured(self, mode):
        if self.isolated is not None:
            return mode in self.isolated
        return self.qwen is not None if mode == "qwen" else self.knowledge is not None

    def origin(self, mode):
        if self.isolated is not None or (mode == "qwen" and self.qwen.transport is not None):
            return "isolated"
        return "external"

    def catalog(self):
        return self.isolated_catalog if self.isolated is not None else self.knowledge.citations

    def scope(self):
        return self.isolated_scope if self.isolated is not None else self.knowledge.scope

    def invoke(self, owner, run, mode, purpose, payload, on_dispatch=None, *, sources=None, on_segment=None):
        if not self.configured(mode):
            raise GenerationError("not_configured")
        if not self.grants.permits(str(owner), str(run), mode, purpose, payload_digest(payload), consume=True):
            raise GenerationError("not_authorized")
        if on_dispatch is not None:
            on_dispatch(self.origin(mode))
        if self.isolated is not None:
            return self.isolated[mode](purpose, payload)
        if mode == "qwen":
            learning = self.five_label_for(owner, run) and purpose == "followup"
            if self.private_learning_only and learning and sources is not None:
                return self.qwen(purpose, payload, sources=sources, **({"on_segment": on_segment} if on_segment else {}))
            return self.qwen(purpose, payload, concepts=learning and term_question(payload["question"]),
                             term_size=learning and mass_size_requested(payload["question"]))
        return self.knowledge.connect(self.knowledge.identity, payload)


def generation_reason(exc):
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "timeout"
    code = str(exc) if isinstance(exc, (GenerationError, ExplainerError)) else ""
    if code in {"not_authorized", "not_configured", "provider_error", "invalid_output", "no_evidence"}:
        return code
    return "provider_error"


def wire_evidence(items):
    try:
        clean = evidence_items([item["score"] for item in items])
        if clean != items:
            raise ValueError
        return clean
    except (ValueError, TypeError, KeyError):
        raise GenerationError("no_evidence") from None


def clean_prose(prose):
    if not isinstance(prose, str) or not prose.strip() or len(prose) > 480 or not re.search(r"[\u3400-\u9fff]", prose):
        raise GenerationError("invalid_output")
    if any(unicodedata.category(char).startswith("C") and char not in "\n\t" for char in prose):
        raise GenerationError("invalid_output")
    return prose.strip()


def grounded_text(prose, evidence, literature=(), *, qwen=False):
    from .v19_grounded_contract import ContractError, check_research_prose

    prose = clean_prose(prose)
    normalized = unicodedata.normalize("NFKC", prose)
    sentences = list(prose_sentences(normalized))
    if qwen and (not 1 <= len(sentences) <= 3 or QWEN_UNSUPPORTED.search(normalized)):
        raise GenerationError("invalid_output")
    references = {item["reference"]: item for item in evidence}
    allowed = [*references, *(entry.id for entry in literature)]
    if CLINICAL_ASSERTION.search(normalized):
        raise GenerationError("invalid_output")
    try:
        check_research_prose(prose, allowed)
    except ContractError:
        raise GenerationError("invalid_output") from None
    if any(f"[{entry.id}]" not in normalized for entry in literature):
        raise GenerationError("invalid_output")
    markers = {f"[{entry.id}]" for entry in literature}
    for sentence in sentences:
        mentioned = {ref for ref in references if re.search(rf"(?<![A-Za-z0-9]){ref}(?![0-9])", sentence, re.IGNORECASE)}
        matched_markers = {marker for marker in markers if marker in sentence}
        limit = QWEN_LIMIT_ONLY.fullmatch(sentence.rstrip("。.!?；; \t")) if qwen else re.search(
            r"未经校准|未校准|仅供研究|研究使用|不能用于诊断|不能作为诊断|不能用于确诊|不是患病概率|材料不足|证据不足",
            sentence,
        )
        if not (mentioned or matched_markers or limit):
            raise GenerationError("invalid_output")
        for marker in matched_markers:
            sentence = sentence.replace(marker, "")
        if qwen:
            for ref in mentioned:
                sentence = re.sub(rf"(?<![A-Za-z0-9]){ref}(?![0-9])", "", sentence, flags=re.IGNORECASE)
            if re.search(r"[0-9]", NUMBER.sub("", sentence)):
                raise GenerationError("invalid_output")
        numbers = [match.group().strip() for match in NUMBER.finditer(sentence)]
        if not numbers:
            continue
        if len(mentioned) != 1:
            raise GenerationError("invalid_output")
        expected = score_display(references[next(iter(mentioned))])
        if qwen:
            if (
                expected is None or len(numbers) != 1 or not DECIMAL_SCORE.fullmatch(numbers[0])
                or Decimal(numbers[0]) != Decimal(expected)
            ):
                raise GenerationError("invalid_output")
        elif set(numbers) != {expected}:
            raise GenerationError("invalid_output")
    return prose


def overview_generation(services, owner, run, items):
    attempted = {}
    try:
        evidence = wire_evidence(items)
        available = {item["reference"]: item for item in evidence if item["score"] is not None}
        if not available:
            raise GenerationError("no_evidence")
        if services is None:
            raise GenerationError("not_configured")
        payload = {"evidence": evidence}
        result = services.invoke(
            owner, run, "qwen", "overview", payload,
            on_dispatch=lambda origin: attempted.update(mode="qwen", origin=origin),
        )
        if not isinstance(result, dict) or set(result) != {"evidence", "highlights", "text"}:
            raise GenerationError("invalid_output")
        if result["evidence"] != evidence or any(
            isinstance(item["score"], bool) for item in result["evidence"]
        ):
            raise GenerationError("invalid_output")
        highlights = result["highlights"]
        if (
            not isinstance(highlights, list) or not 1 <= len(highlights) <= 2
            or any(not isinstance(ref, str) or ref not in available for ref in highlights)
            or len(set(highlights)) != len(highlights)
        ):
            raise GenerationError("invalid_output")
        prose = grounded_text(result["text"], evidence, qwen=True)
        if any(not re.search(rf"(?<![A-Za-z0-9]){ref}(?![0-9])", prose, re.IGNORECASE) for ref in highlights):
            raise GenerationError("invalid_output")
        return {
            "status": "generated", "mode": "qwen", "origin": services.origin("qwen"),
            "text": prose, "evidence": evidence, "highlights": [available[ref] for ref in highlights],
        }
    except Exception as exc:  # noqa: BLE001 - service failure leaves the local reading available
        return {"status": "fallback", "reason": generation_reason(exc), **attempted}


def followup_payload(services, mode, question, items, history):
    payload = {"question": question, "evidence": wire_evidence(items), "history": history}
    if mode == "knowledge" and services and services.configured(mode):
        payload["knowledge_scope"] = services.scope()
    return payload


def five_label_payload(services, mode, question, items, reference, prior_references, *, include_scores):
    canonical = wire_evidence(items)
    normalized = unicodedata.normalize("NFKC", question)
    if mode == "qwen" and mass_size_requested(normalized):
        return {"question": question, "evidence": [{**canonical[4], "score": None}]}
    if mode == "qwen" and term_question(normalized):
        by_ref = {item["reference"]: item for item in canonical}
        return {"question": question, "evidence": [
            {**by_ref[ref], "score": None} for ref in concept_references(normalized)
        ]}
    named = set(re.findall(r"(?<![A-Z0-9])E[1-5](?![0-9])", normalized.upper()))
    named.update(item["reference"] for item in canonical if item["label"] in normalized)
    if not named and reference:
        named.add(reference)
    if not named and re.search(r"上一轮|上轮|刚才|前面|第一项|第二项|哪一项|这项|该项|它们", normalized):
        named.update(prior_references)
    selected = [
        {**item, "score": item["score"] if include_scores else None}
        for item in canonical if item["reference"] in named
    ]
    if mode == "knowledge":
        return {"question": question, "references": [item["reference"] for item in selected],
                **({"knowledge_scope": services.scope()} if services.configured(mode) else {})}
    return {"question": question, "evidence": selected}


def term_question(question):
    return bool(TERM_WORDS.search(SCORE_MEANING.sub("", unicodedata.normalize("NFKC", question))))


def ordered_references(text, *, aliases=None):
    matches = []
    for index, label in enumerate(LABELS, 1):
        reference = f"E{index}"
        names = (label, *((aliases or {}).get(reference, ())))
        named = "|".join(re.escape(name) for name in names)
        found = re.search(rf"(?<![A-Z0-9]){reference}(?![0-9])|{named}", text, re.IGNORECASE)
        if found:
            matches.append((found.start(), reference))
    return [ref for _, ref in sorted(matches)]


def concept_references(question):
    clauses = CLAUSE_BREAK.split(question)
    terms = [part for part in clauses if TERM_WORDS.search(SCORE_MEANING.sub("", part))]
    # Terms can be named separately before the clause asking for their definitions.
    words = "，".join(part for part in clauses if part in terms or not SCORE_WORDS.search(part))
    named = ordered_references(words)
    preferred = re.search(r"先(.+?)(?:再|然后|其次)(.+)", words)
    if preferred:
        sequence = ordered_references(preferred[1]) + ordered_references(preferred[2])
        if len(set(sequence)) >= 2:
            return list(dict.fromkeys([*sequence, *named]))
    return named


def mixed_score_references(question):
    refs = []
    for clause in CLAUSE_BREAK.split(question):
        if SCORE_WORDS.search(clause):
            refs.extend(ordered_references(clause))
    return set(refs)


def validate_five_label_payload(services, mode, payload, *, natural=False, public_image_score=False):
    required = {"question", "references", "knowledge_scope"} if mode == "knowledge" else {"question", "evidence"}
    if set(payload) != required or not isinstance(payload["question"], str) or not 1 <= len(payload["question"]) <= 500:
        raise GenerationError("not_authorized")
    if mode == "knowledge":
        refs = payload["references"]
        if (payload["knowledge_scope"] != services.scope() or not isinstance(refs, list)
                or any(not isinstance(ref, str) or not re.fullmatch(r"E[1-5]", ref) for ref in refs)
                or refs != sorted(set(refs))):
            raise GenerationError("not_authorized")
        return [item for item in evidence_items([None] * len(LABELS)) if item["reference"] in refs]
    evidence = payload["evidence"]
    if not isinstance(evidence, list) or len(evidence) > 5:
        raise GenerationError("not_authorized")
    try:
        refs = [item["reference"] for item in evidence]
        size = mass_size_requested(payload["question"])
        concepts = term_question(payload["question"])
        expected = sorted(set(refs)) if natural else ["E5"] if size else (
            concept_references(unicodedata.normalize("NFKC", payload["question"])) if concepts else sorted(set(refs))
        )
        if refs != expected:
            raise ValueError
        scores = [None] * len(LABELS)
        for item in evidence:
            if not re.fullmatch(r"E[1-5]", item["reference"]):
                raise ValueError
            scores[int(item["reference"][-1]) - 1] = item["score"]
        if (size or concepts or services.private_learning_only and not public_image_score) and any(score is not None for score in scores):
            raise ValueError
        canonical = {item["reference"]: item for item in evidence_items(scores)}
        if evidence != [canonical[ref] for ref in refs]:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise GenerationError("not_authorized") from None
    return evidence


def concept_answer(output, payload, local_evidence):
    if not isinstance(output, dict) or set(output) != {"kind", "concepts", "literature"} or output["literature"] != []:
        raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_SHAPE)
    if output["kind"] == "no_basis" and output["concepts"] == []:
        return concept_unavailable()
    concepts = output["concepts"]
    requested = payload["evidence"]
    if output["kind"] != "concepts" or not isinstance(concepts, list):
        raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_SHAPE)
    if not requested or len(concepts) != len(requested):
        return concept_unavailable()
    parsed = []
    for item, expected in zip(concepts, requested, strict=True):
        if not isinstance(item, dict) or set(item) != {"reference", "text"}:
            raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_SHAPE)
        if item["reference"] != expected["reference"]:
            return concept_unavailable()
        try:
            prose = clean_prose(item["text"])
            if len(prose) > 150:
                raise GenerationError("invalid_output")
        except GenerationError:
            raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_TEXT) from None
        normalized = unicodedata.normalize("NFKC", prose)
        if CLINICAL_ASSERTION.search(normalized):
            raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_CLINICAL)
        if re.search(r"\d|[%‰‱]", normalized) or (
            expected["reference"] == "E5" and MASS_DEFINITION_MEASUREMENT.search(normalized)
        ):
            raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_NUMBER)
        if TERM_SCOPE.search(normalized):
            raise GenerationError("invalid_output", detail=RejectionDetail.CONCEPT_SCOPE)
        parsed.append({"label": expected["label"], "text": prose})
    score_refs = mixed_score_references(unicodedata.normalize("NFKC", payload["question"]))
    facts = [item for item in local_evidence if item["reference"] in score_refs]
    return {
        "text": "\n".join(f"{item['label']}：{item['text']}" for item in parsed),
        "concepts": parsed, "references": [item["reference"] for item in facts], "focus": None,
        "evidence": facts, "literature": [],
    }


def term_size_answer(output):
    if output == {"kind": "no_basis"}:
        return {"text": "Qwen 本轮未返回可核对的肺部肿块尺寸界限。",
                "references": [], "focus": None, "literature": [], "evidence": []}
    if (not isinstance(output, dict) or set(output) != {"kind", "reference", "comparator", "value", "unit", "scope"}
            or (output["kind"], output["reference"], output["comparator"], output["scope"])
            != ("term_size", "E5", ">", "pulmonary-imaging-terminology")
            or type(output["value"]) not in (int, float)
            or (output["unit"], output["value"]) not in (("cm", 3), ("mm", 30))):
        raise GenerationError("invalid_output")
    return {**mass_size_answer(), "literature": [], "evidence": []}


def concept_unavailable():
    return {"text": "本轮缺少足够依据解释所问术语。可以明确术语后再问。",
            "references": [], "focus": None, "evidence": [], "literature": []}


def followup_answer(services, mode, output, evidence):
    matched = []
    if mode == "knowledge":
        if not isinstance(output, dict) or set(output) != {"answer", "matched_sources"}:
            raise GenerationError("invalid_output")
        matched = output["matched_sources"]
        output = output["answer"]
        if not isinstance(matched, list) or len(matched) > 30 or any(not isinstance(cid, str) for cid in matched):
            raise GenerationError("invalid_output")
    if not isinstance(output, dict) or set(output) != {"kind", "references", "literature", "text"}:
        raise GenerationError("invalid_output")
    kind = output["kind"]
    refs, ids = output["references"], output["literature"]
    source = {item["reference"]: item for item in evidence}
    allowed = {entry.id: entry for entry in services.catalog()} if mode == "knowledge" else {}
    if (
        kind not in ("scores", "limitations", "no_basis", "knowledge")
        or not isinstance(refs, list) or len(refs) > 5
        or any(not isinstance(ref, str) or ref not in source for ref in refs) or len(set(refs)) != len(refs)
        or not isinstance(ids, list) or len(ids) > 3
        or any(not isinstance(cid, str) or cid not in allowed for cid in ids) or len(set(ids)) != len(ids)
        or not set(matched) <= allowed.keys() or not set(ids) <= set(matched)
        or (bool(matched) != bool(ids))
        or (kind == "scores" and (not refs or any(source[ref]["score"] is None for ref in refs)))
        or (kind == "limitations" and not refs)
        or (kind == "no_basis" and refs) or bool(ids) != (kind == "knowledge")
        or (mode == "qwen" and kind == "knowledge")
    ):
        raise GenerationError("invalid_output")
    facts = [source[ref] for ref in refs]
    citations = [allowed[cid] for cid in ids]
    if kind == "no_basis":
        prose = clean_prose(output["text"])
        if mode == "qwen" and not 1 <= len(list(prose_sentences(prose))) <= 3:
            raise GenerationError("invalid_output")
        answer = "本轮没有足够的依据回答。可查看现有 Evidence 或缩小问题范围。"
    else:
        answer = grounded_text(output["text"], facts, citations, qwen=mode == "qwen")
        if kind == "limitations" and not any(
            re.search(rf"(?<![A-Za-z0-9]){ref}(?![0-9])", answer, re.IGNORECASE) for ref in refs
        ):
            raise GenerationError("invalid_output")
    if mode == "knowledge" and not ids:
        answer += "本轮未检索到可引用的获准文献。"
    return {
        "text": answer, "references": refs, "focus": refs[0] if refs else None,
        "evidence": facts, "literature": [entry.snapshot() for entry in citations],
        "zero_hits": mode == "knowledge" and not ids,
    }


def saved_generation(conn, run_id):
    return conn.execute(
        text("SELECT result->'overview_generation' FROM vision_research_stages WHERE run_id=:run AND name='check'"),
        {"run": run_id},
    ).scalar_one_or_none()


def active_generation_session(conn, owner, session_hash):
    if not session_hash:
        return False
    return conn.execute(text("""
        SELECT EXISTS(
            SELECT 1 FROM vision_sessions s JOIN vision_users u ON u.id=s.user_id
            WHERE s.token_hash=:token AND s.user_id=:owner AND s.expires_at>now()
              AND to_jsonb(u)->>'disabled_at' IS NULL
        )
    """), {"token": session_hash, "owner": owner}).scalar_one()


def generated_followup(engine, run, owner, turn, base, body_key, session_hash, mode, generation, services, context,
                       sample_eligible=None, streaming=False, operation=None):
    invited = bool(services and services.private_learning_only)

    def bound_scope(conn):
        if not active_generation_session(conn, owner, session_hash) or not dependencies_readable(
            conn, services, owner, generation, ()
        ):
            return None
        try:
            scope = context(conn, run, owner, base)
            if scope["key"] != body_key or invited and (
                sample_eligible is None or not sample_eligible(scope) or not services.five_label_for(owner, run)
            ):
                return None
            return scope
        except HTTPException:
            return None

    params = {"turn": turn, "run": run, "owner": owner, "mode": mode, "body_key": body_key}
    generation = dict(generation)
    answer = None
    error = None

    def dispatched(origin):
        generation["origin"] = origin
        generation["executed_mode"] = mode

    try:
        with engine.begin() as conn:
            pending = conn.execute(text("""
                SELECT 1 FROM vision_followup_turns
                WHERE id=:turn AND run_id=:run AND owner_id=:owner AND requested_mode=:mode
                  AND body_key=:body_key AND status='pending'
            """), params).first()
            if not pending:
                return
            bound = bound_scope(conn)
            if not bound:
                raise GenerationError("source_changed")
        if services is None:
            raise GenerationError("not_configured")
        payload = generation["payload"]
        five_label = generation.get("contract") == FIVE_LABEL_CONTRACT
        eligible = services.five_label_for(owner, run)
        if five_label:
            if services.private_learning_only and generation.get("learning_policy") != "public-sample-v1":
                raise GenerationError("not_authorized")
            if not eligible or not services.configured(mode):
                raise GenerationError("not_configured")
            public_image_score = generation.get("public_image_score") is True
            evidence = validate_five_label_payload(services, mode, payload,
                natural=generation.get("public_natural", False), public_image_score=public_image_score)
            if public_image_score:
                references = ordered_references(payload["question"])
                expected = [item for item in wire_evidence(bound["evidence"]) if item["reference"] in references]
                if mode != "qwen" or not invited or not expected or evidence != expected:
                    raise GenerationError("not_authorized")
        elif eligible:
            raise GenerationError("not_authorized")
        else:
            evidence = payload["evidence"]
        if mode == "knowledge" and services.configured(mode) and payload.get("knowledge_scope") != services.scope():
            raise GenerationError("not_authorized")
        natural = bool(services.private_learning_only and generation.get("public_natural"))
        sources = None
        compound = effusion_location = False
        required_references = ()
        if natural and mode == "qwen":
            labels = [item["reference"] for item in evidence]
            compound = pneumothorax_compound(payload["question"], labels)
            effusion_location = effusion_location_question(payload["question"], labels)
            required_references = ("K7", "K8") if compound else ("K3",) if effusion_location else ()
            sources = public_sources(payload["question"], labels)
            if not sources or (effusion_location and not effusion_location_source_only(sources)):
                raise GenerationError("no_evidence")
        def publish(segments):
            if rejection := teaching_failure(segments[-1], sources):
                if rejection == "no_evidence":
                    raise GenerationError("no_evidence")
                raise GenerationError("invalid_output", detail=RejectionDetail(f"teaching_{rejection}"))
            combined = teaching_segments(segments)
            if len(combined["text"]) > 480:
                raise GenerationError("invalid_output")
            with engine.begin() as conn:
                if not bound_scope(conn):
                    raise GenerationError("source_changed")
                write_preview(conn, turn, combined["text"])
            wake_subscribers(operation)

        stream = streaming and sources is not None and not compound and not effusion_location and isinstance(services.qwen, QwenAdapter)
        data = services.invoke(owner, run, mode, "followup", payload, on_dispatch=dispatched, sources=sources,
                               on_segment=publish if stream else None)
        if sources is not None:
            if effusion_location:
                data = bind_effusion_location_reference(data)
            if rejection := teaching_failure(
                data, sources, required_references=required_references, effusion_location=effusion_location,
            ):
                if rejection == "no_evidence":
                    raise GenerationError("no_evidence")
                detail = RejectionDetail(f"teaching_{rejection}")
                answer = verified_teaching_fallback(payload["question"], sources, compound=compound)
                if answer is None:
                    raise GenerationError("invalid_output", detail=detail)
                generation["rejection_detail"] = detail.value
                generation["local_fallback"] = {"error_code": "invalid_output", "rejection_detail": detail.value}
            else:
                answer = validated_teaching(data, sources)
        elif five_label and mode == "qwen" and mass_size_requested(payload["question"]):
            answer = term_size_answer(data)
        elif five_label and mode == "qwen" and term_question(payload["question"]):
            answer = concept_answer(data, payload, bound["evidence"])
        else:
            answer = followup_answer(services, mode, data, evidence)
            if generation.get("public_image_score"):
                answer["text"] += f" 分数来源为本次运行的模型输出（{bound['model']}）。"
        if five_label and mode == "knowledge":
            answer["evidence"] = []
    except Exception as exc:  # noqa: BLE001 - retain the question and sanitized status
        error = "source_changed" if isinstance(exc, GenerationError) and str(exc) == "source_changed" else generation_reason(exc)
        if error == "invalid_output" and isinstance(exc, GenerationError) and isinstance(exc.detail, RejectionDetail):
            generation["rejection_detail"] = exc.detail.value
    with engine.begin() as conn:
        if answer and not bound_scope(conn):
            answer, error = None, "source_changed"
            generation.pop("local_fallback", None)
        conn.execute(text("""
            UPDATE vision_followup_turns
            SET status=:status, answer=CAST(:answer AS jsonb), error_code=:error,
                focus=:focus, generation=CAST(:generation AS jsonb), finished_at=now()
            WHERE id=:turn AND run_id=:run AND owner_id=:owner AND requested_mode=:mode
              AND body_key=:body_key AND status='pending'
        """), {
            **params, "status": "succeeded" if answer else "failed", "error": error,
            "answer": json.dumps(answer, ensure_ascii=False) if answer else None,
            "focus": answer["focus"] if answer else None,
            "generation": json.dumps(generation, ensure_ascii=False),
        })
