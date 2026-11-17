import json

import pytest

from medical_vision_api import knowledge_retrieval as retrieval
from medical_vision_api.knowledge import CATALOG
from medical_vision_api.run_contract import LABELS


def test_catalog_has_five_explicitly_sourced_results():
    for index, label in enumerate(LABELS, 1):
        result = retrieval.retrieve_by_label(label)
        assert result["status"] == "matched"
        assert result["catalog_sha256"] == retrieval.BASE_CATALOG_SHA256
        item = result["entries"][0]
        assert item["knowledge_id"] == f"K{index}"
        assert item["excerpt"]["kind"] == "source_quote"
        assert item["concept"]["kind"] == "authored_explanation"
        assert all(item["source"].values())
        assert all(item["license"].values())
    assert retrieval.retrieve_by_label("未知标签")["status"] == "no_match"


def test_removing_one_entry_does_not_hide_the_others(tmp_path):
    catalog = json.loads(CATALOG.read_bytes())
    del catalog["E2"]
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog, ensure_ascii=False))
    assert (
        retrieval.retrieve_by_label("心影增大", catalog_path=path)["status"]
        == "no_match"
    )
    for label in ("肺不张", "积液", "气胸", "肿块"):
        assert (
            retrieval.retrieve_by_label(label, catalog_path=path)["status"] == "matched"
        )


def test_corruption_cannot_turn_into_no_match_or_misattribute_a_label(
    tmp_path, monkeypatch
):
    path = tmp_path / "catalog.json"
    for content in (b"{broken", b"\xff", b"[]"):
        path.write_bytes(content)
        assert (
            retrieval.retrieve_by_label("肺不张", catalog_path=path)["status"]
            == "read_failed"
        )
    assert (
        retrieval.retrieve_by_label("肺不张", catalog_path=tmp_path / "missing")[
            "status"
        ]
        == "read_failed"
    )
    catalog = json.loads(CATALOG.read_bytes())
    catalog["E2"]["label"] = "肺不张"
    del catalog["E1"]
    path.write_text(json.dumps(catalog, ensure_ascii=False))
    assert (
        retrieval.retrieve_by_label("肺不张", catalog_path=path)["status"]
        == "read_failed"
    )
    # Packaged mode must reject even a valid but altered catalog.
    path.write_text("{}")
    monkeypatch.setattr(retrieval, "CATALOG", path)
    assert retrieval.retrieve_by_label("肺不张")["status"] == "read_failed"


def test_empty_label_is_programmer_error():
    with pytest.raises(ValueError):
        retrieval.retrieve_by_label(" ")
