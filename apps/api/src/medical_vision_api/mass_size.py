"""Approved local passage for the pulmonary imaging usage of mass."""
import hashlib
import json
from copy import deepcopy

MASS_SIZE = {
    "knowledge_id": "K6",
    "label": "肺部肿块的尺寸界限",
    "concept": {
        "text": "按这份胸部影像资料的术语分类，直径大于 3 厘米（30 毫米）的实性或部分实性局灶性肺部阴影称为肿块。",
        "kind": "authored_explanation",
    },
    "excerpt": {
        "text": "A mass is defined as an opacity (solid or partly solid) measuring >3 cm",
        "kind": "source_quote",
    },
    "limitation": "这是影像术语的尺寸界限。",
    "source": {
        "title": "CT Diagnosis and Management of Focal Lung Disease",
        "organization": "Gerald F. Abbott、Ioannis Vlahos · Springer",
        "version": "2019 年版",
        "location": "章首 §5.1 之前的分类段",
        "url": "https://link.springer.com/chapter/10.1007/978-3-030-11149-6_5",
    },
    "license": {"name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"},
}


def mass_size_answer():
    return frozen_answer(MASS_SIZE, "vision-v0.47-mass-size-v1", "E5")


def frozen_answer(source, corpus_version, focus):
    entry = deepcopy(source)
    raw = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return {
        "text": entry["concept"]["text"] + entry["limitation"],
        "references": [entry["knowledge_id"]],
        "focus": focus,
        "knowledge_refs": [{
            "reference": entry["knowledge_id"], "corpus_version": corpus_version,
            "catalog_sha256": hashlib.sha256(raw).hexdigest(), "entry": entry,
        }],
    }
