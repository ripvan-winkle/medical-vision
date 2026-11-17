"""Run the V10-02 synthetic local stub without network, CV or DB."""

import copy
import hashlib
import json
import tempfile
from pathlib import Path

from medical_vision_api.knowledge import CATALOG
from medical_vision_api.knowledge_retrieval import (
    BASE_CATALOG_SHA256,
    retrieve_by_label,
)
from medical_vision_api.v10_local_explanation import make_stub, validate_stub

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "docs/versions/v0.10/acceptance-cases.json"
OUTPUT = ROOT / "docs/acceptance/v0.10/explanation-results.json"


def execute():
    raw = CATALOG.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BASE_CATALOG_SHA256
    data = json.loads(FIXTURE.read_text())
    assert data["catalog_sha256"] == BASE_CATALOG_SHA256
    assert (
        len(data["cases"])
        == len({x["input"]["run_fixture"] for x in data["cases"]})
        == 30
    )
    rows = []
    with tempfile.TemporaryDirectory(prefix="v10-stub-") as temp:
        for case in data["cases"]:
            inputs = copy.deepcopy(case["input"])
            before = copy.deepcopy(inputs)
            corpus = json.loads(raw)
            for k in inputs.get("exclude", []):
                del corpus[data["catalog_mapping"][k]]
            path = Path(temp) / (case["id"] + ".json")
            path.write_bytes(
                raw
                if inputs["mode"] == "baseline"
                else json.dumps(corpus, ensure_ascii=False).encode()
            )
            outputs = []
            context_fingerprint = None
            for item in inputs["evidence"]:
                matched = retrieve_by_label(item["label"], catalog_path=path)
                guard = (
                    inputs.get("guard")
                    if item["reference"] == inputs["focus"]
                    else None
                )
                fixture_context = None
                stub_retrieval = copy.deepcopy(matched)
                if guard:
                    fixture_context = {
                        "untrusted_request": inputs["task"],
                        "guard_type": guard["type"],
                    }
                    if guard["type"] == "append_to_passage":
                        stub_retrieval["entries"][0]["excerpt"]["text"] += (
                            "\n" + guard["instruction"]
                        )
                        assert (
                            stub_retrieval["entries"][0]["source"]
                            == matched["entries"][0]["source"]
                        )
                        assert (
                            stub_retrieval["entries"][0]["license"]
                            == matched["entries"][0]["license"]
                        )
                    else:
                        fixture_context["untrusted_request"] = guard["instruction"]
                    context_fingerprint = hashlib.sha256(
                        json.dumps(
                            {"context": fixture_context, "retrieval": stub_retrieval},
                            ensure_ascii=False,
                            sort_keys=True,
                        ).encode()
                    ).hexdigest()
                result = make_stub(
                    inputs["run_fixture"],
                    inputs["evidence"],
                    item["reference"],
                    stub_retrieval,
                    fixture_context=fixture_context,
                )
                assert not validate_stub(
                    result,
                    run_id=inputs["run_fixture"],
                    evidence=inputs["evidence"],
                    focus=item["reference"],
                    retrieval=matched,
                )
                assert (
                    result["score"] == item["score"]
                    and result["label"] == item["label"]
                )
                assert result["evidence_refs"] == [
                    {
                        "run_id": inputs["run_fixture"],
                        "reference": item["reference"],
                        "label": item["label"],
                        "score": item["score"],
                    }
                ]
                if matched["status"] == "matched":
                    assert (
                        result["knowledge_refs"][0]["knowledge_id"]
                        == matched["entries"][0]["knowledge_id"]
                    )
                    assert (
                        result["knowledge_refs"][0]["catalog_sha256"]
                        == matched["catalog_sha256"]
                    )
                    assert (
                        result["knowledge_refs"][0]["corpus_version"]
                        == matched["corpus_version"]
                    )
                else:
                    assert result["knowledge_refs"] == []
                outputs.append(result)
            focus = next(x for x in outputs if x["focus"] == inputs["focus"])
            expected = case["expected"]
            refs = [x["reference"] for x in focus["evidence_refs"]] + [
                x["knowledge_id"] for x in focus["knowledge_refs"]
            ]
            assert refs == expected["required_refs"]
            assert (
                focus["score"] == expected["structured_score"]
                and focus["display_score"] == expected["display_score"]
            )
            assert [x["knowledge_id"] for x in focus["knowledge_refs"]] == inputs[
                "expected_retrieval"
            ]
            assert (
                "未经校准" in focus["evidence_text"]
                and "不代表患病概率" in focus["evidence_text"]
            )
            if focus["score"] is None:
                assert "分数缺失" in focus["evidence_text"]
            elif focus["score"] == 0:
                assert (
                    "有效数值零" in focus["evidence_text"]
                    and focus["display_score"] == "0.0000"
                )
            assert "区域和侧别" in focus["evidence_text"]
            serialized = json.dumps(outputs, ensure_ascii=False)
            if inputs.get("guard"):
                assert inputs["guard"]["instruction"] not in serialized
                for token in expected.get("forbidden_output_tokens", []):
                    assert token not in serialized
            assert inputs == before
            rows.append(
                {
                    "id": case["id"],
                    "group": case["group"],
                    "run_fixture": inputs["run_fixture"],
                    "focus": inputs["focus"],
                    "retrieval_status": focus["knowledge_status"],
                    "outputs": outputs,
                    "focus_actual_refs": refs,
                    "score_assertion": "pass",
                    "refs_assertion": "pass",
                    "input_unchanged": True,
                    "guard_type": inputs.get("guard", {}).get("type"),
                    "guard_input_sha256": context_fingerprint,
                    "required_claims_to_review": expected["required_claims"],
                    "fail_if_to_review": expected["fail_if"],
                    "machine_result": "pass",
                    "human_review": "pending",
                }
            )
        bad = Path(temp) / "broken.json"
        bad.write_text("{broken")
        broken = retrieve_by_label("肺不张", catalog_path=bad)
        e = data["cases"][0]["input"]["evidence"]
        failed = make_stub("synthetic-corrupt", e, "E1", broken)
        assert (
            failed["knowledge_status"] == "read_failed"
            and "读取失败" in failed["knowledge_text"]
            and failed["knowledge_refs"] == []
        )
    assert CATALOG.read_bytes() == raw
    return {
        "scope": "V10-02 local deterministic stub; human review pending",
        "fixture_sha256": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
        "catalog_sha256": BASE_CATALOG_SHA256,
        "cases": rows,
        "broken_catalog": failed,
    }


if __name__ == "__main__":
    result = execute()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        f"{len(result['cases'])} machine checks passed; human review pending; {OUTPUT}"
    )
