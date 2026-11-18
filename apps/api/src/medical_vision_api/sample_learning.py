"""Versioned teaching notes for the registered NIH sample byte identities."""

from .cv_contract import MODEL_VERSION
from .sample_provenance import REGISTERED_SAMPLE_HASHES

VERSION = "nih-cxr14-sample-learning-v1"
SOURCE_URL = "https://nihcc.app.box.com/v/ChestXray-NIHCC/file/219760887468"
SOURCE_METADATA_SHA256 = "c69a6daca3549af707ca9cacbdf9f9a7b6a9188e8c61157df653520bb72d8eb1"
LABELS = {
    "Pleural_Thickening": "胸膜增厚",
    "Atelectasis": "肺不张",
    "Effusion": "胸腔积液",
    "No Finding": "数据集标记无发现",
    "Infiltration": "浸润影",
}
FINDINGS = {"Atelectasis": "E1", "Effusion": "E3"}
SAMPLES = {
    "sample-1": (
        "00012188_000.png",
        ("Pleural_Thickening",),
        "absent",
        "为什么原标注是胸膜增厚，模型仍会给出气胸等五项分数？",
        "打开气胸 E4 的原标注对照，找出原标注与模型标签的区别，再查看本次气胸原值。",
    ),
    "sample-2": (
        "00000019_000.png",
        ("Atelectasis", "Effusion", "Pleural_Thickening"),
        "holdout",
        "三条原标注中，哪些属于当前模型的五项？",
        "分别对照肺不张 E1、积液 E3，找出与模型标签重合的两项及超出五项的胸膜增厚。",
    ),
    "sample-3": (
        "00000073_000.png",
        ("No Finding",),
        "train",
        "为什么数据集标记无发现时，模型仍会给出五项读数？",
        "打开任一项原标注对照，将数据集的 No Finding 与该项模型读数分别记下。",
    ),
    "sample-4": (
        "00000258_000.png",
        ("Infiltration",),
        "train",
        "原标注浸润影和模型标签肺不张是一回事吗？",
        "打开肺不张 E1 的原标注对照，核对五项中是否包含浸润影，再查看 E1 的原始分数。",
    ),
    "sample-5": (
        "00001075_000.png",
        ("Infiltration",),
        "absent",
        "两张原标注都是浸润影的样例，模型对同一个标签会给出相同分数吗？",
        "查看本例积液 E3 的原值，再与样例 4 的同模型同一项原值对照。",
    ),
}


def for_registered_sample(
    sample_id: str, source_hash: str | None, approved_hash: str,
) -> dict | None:
    note = SAMPLES.get(sample_id)
    if note is None or REGISTERED_SAMPLE_HASHES.get(sample_id) != (source_hash, approved_hash):
        return None
    image, labels, split, question, comparison = note
    return {
        "version": VERSION,
        "sample_id": sample_id,
        "source_entry": image,
        "source_name": "NIH Clinical Center · Data_Entry_2017_v2020",
        "source_url": SOURCE_URL,
        "source_metadata_sha256": SOURCE_METADATA_SHA256,
        "source_view": "PA",
        "source_labels": [
            {"name": label, "meaning": LABELS[label], "reference": FINDINGS.get(label)}
            for label in labels
        ],
        "training_model": MODEL_VERSION,
        "training_split": split,
        "question": question,
        "comparison": comparison,
    }


def for_sample_input(source_kind: str, input_hash: str) -> dict | None:
    if source_kind != "sample":
        return None
    for sample_id, (source_hash, approved_hash) in REGISTERED_SAMPLE_HASHES.items():
        if input_hash == approved_hash:
            return for_registered_sample(sample_id, source_hash, approved_hash)
    return None
