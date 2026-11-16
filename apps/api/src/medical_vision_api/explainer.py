"""Offline-testable text-only adapter; no configuration is read or calls made automatically."""

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from .run_contract import evidence_items, explanation_request


class ExplainerError(Exception):
    """Sanitized error; never include request, response, key, or provider text."""


@dataclass(frozen=True)
class ExplainerConfig:
    base_url: str
    model: str
    api_key: str = field(repr=False)


PROMPT_VERSION = "v03-evidence-explanation-v4"
PROVIDER = "aliyun-bailian-beijing"
SCORE_PRESENT_TEXT = "该项为未校准的研究模型输出，仅供研究。"
SCORE_MISSING_TEXT = "该项分数缺失，仅供研究。"

SYSTEM_PROMPT = (
    "只返回一个 JSON 对象，不要代码围栏或额外文字。顶层只有 items 数组，"
    "按输入 E1 至 E5 原顺序恰好返回五项。每项只有 reference、label、score、text 字段；"
    "reference、label 和 score 必须逐字照抄输入，不舍入，缺失 score 保持 null。"
    "每项 text 必须严格使用以下对应句子，不得增删或改写："
    f"score 非 null 时为「{SCORE_PRESENT_TEXT}」；"
    f"score 为 null 时为「{SCORE_MISSING_TEXT}」。"
    "不得依据分数宣称影像迹象、病变存在或不存在、支持或排除疾病，"
    "不得推断部位、严重程度、概率或医学结论。"
)


def validate_url(base_url: str) -> str:
    parts = urlsplit(base_url)
    host = parts.hostname or ""
    allowed = host == "dashscope.aliyuncs.com" or bool(
        re.fullmatch(r"[a-z0-9-]+\.cn-beijing\.maas\.aliyuncs\.com", host)
    )
    if (
        parts.scheme != "https"
        or not allowed
        or parts.username
        or parts.password
        or parts.port is not None
        or parts.query
        or parts.fragment
        or parts.path.rstrip("/") != "/compatible-mode/v1"
    ):
        raise ExplainerError("invalid_endpoint")
    return base_url.rstrip("/") + "/chat/completions"


def explain(
    config: ExplainerConfig,
    items: list[dict[str, Any]],
    *,
    authorized: bool = False,
    transport: httpx.BaseTransport | None = None,
    strict_text: bool = False,
) -> list[dict[str, Any]]:
    if not authorized:
        raise ExplainerError("not_authorized")
    endpoint = validate_url(config.base_url)
    if not config.model or not config.api_key:
        raise ExplainerError("not_configured")
    try:
        clean = evidence_items([x["score"] for x in items])
        if any(
            x.get("reference") != y["reference"] or x.get("label") != y["label"]
            for x, y in zip(items, clean, strict=True)
        ):
            raise ValueError("unexpected evidence")
        content = json.dumps(
            explanation_request(clean), ensure_ascii=False, separators=(",", ":")
        )
        with httpx.Client(
            transport=transport,
            timeout=httpx.Timeout(30.0),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = client.post(
                endpoint,
                headers={"Authorization": "Bearer " + config.api_key},
                json={
                    "model": config.model,
                    **(
                        {
                            "enable_thinking": False,
                            "response_format": {"type": "json_object"},
                        }
                        if config.model == "qwen3.8-flash"
                        else {}
                    ),
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": content},
                    ],
                    "max_tokens": 512,
                    "stream": False,
                },
            )
        if response.status_code != 200:
            raise ExplainerError("provider_error")
        try:
            envelope = response.json()
        except ValueError:
            raise ExplainerError("provider_json") from None
        try:
            choice = envelope["choices"][0]
            finish_reason = choice["finish_reason"]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ExplainerError("provider_envelope") from None
        if finish_reason != "stop":
            raise ExplainerError("incomplete_output")
        if not isinstance(content, str):
            raise ExplainerError("provider_envelope")
        try:
            output = json.loads(content)
        except ValueError:
            raise ExplainerError("content_json") from None
        if (
            not isinstance(output, dict)
            or set(output) != {"items"}
            or not isinstance(output["items"], list)
        ):
            raise ExplainerError("content_structure")
        result = output["items"]
        if len(result) != 5:
            raise ExplainerError("items_count")
        for index, item in enumerate(result):
            if not isinstance(item, dict) or set(item) != {
                "reference",
                "label",
                "score",
                "text",
            }:
                raise ExplainerError("item_shape")
            score = item["score"]
            if (
                not isinstance(item["reference"], str)
                or not isinstance(item["label"], str)
                or not isinstance(item["text"], str)
                or not item["text"].strip()
                or (
                    score is not None
                    and (
                        isinstance(score, bool)
                        or not isinstance(score, (int, float))
                        or not math.isfinite(score)
                    )
                )
            ):
                raise ExplainerError("item_shape")
            if strict_text:
                if any(
                    item[key] != clean[index][key]
                    for key in ("reference", "label", "score")
                ):
                    raise ExplainerError("content_mismatch")
                expected_text = (
                    SCORE_MISSING_TEXT
                    if clean[index]["score"] is None
                    else SCORE_PRESENT_TEXT
                )
                if item["text"] != expected_text:
                    raise ExplainerError("content_unsafe")

        return result
    except ExplainerError:
        raise
    except httpx.TimeoutException as exc:
        raise ExplainerError("timeout") from exc
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        json.JSONDecodeError,
    ) as exc:
        raise ExplainerError("request_or_response_error") from exc
