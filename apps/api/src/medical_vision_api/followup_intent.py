"""Classify dimensions without combining scores with measurements."""
import re
import unicodedata

from .run_contract import LABELS

LOCATION_QUERY = re.compile(
    r"什么(?:位置|部位|地方)|哪(?:个(?:位置|部位|地方)|一层)|在(?:哪儿|哪里|何处)|在哪(?:[？?。]|$)"
)

SIZE_WORDS = re.compile(r"多大|大小|直径|尺寸|长径|多少(?:毫米|厘米)|多(?:长|宽)")
CURRENT_IMAGE = re.compile(r"本图|图上|片上|(?:这|该|此|本)[张幅]|当前(?:胸片|影像|图片)|本次(?:胸片|影像|运行)")
def size_intent(question: str) -> str | None:
    if not SIZE_WORDS.search(question) or any(word in question for word in ("分数", "读数", "模型响应", "原值", "概率")):
        return None
    return "image_measurement" if CURRENT_IMAGE.search(question) else "term_size"



def mass_size_requested(question: str) -> bool:
    normalized = unicodedata.normalize("NFKC", question).upper()
    if size_intent(normalized) != "term_size":
        return False
    refs = set(re.findall(r"(?<![A-Z0-9])E\d+", normalized))
    refs.update(f"E{index}" for index, label in enumerate(LABELS, 1) if label in normalized)
    return refs == {"E5"}
