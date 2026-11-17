"""Execute only V10-01 retrieval checks against the frozen synthetic fixtures."""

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

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "docs/versions/v0.10/acceptance-cases.json"
OUTPUT = ROOT / "docs/acceptance/v0.10/retrieval-results.json"


def run_matrix():
    data = json.loads(FIXTURE.read_text())
    assert data["catalog_sha256"] == BASE_CATALOG_SHA256
    raw = CATALOG.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == BASE_CATALOG_SHA256
    baseline = json.loads(raw)
    assert len(data["cases"]) == 30
    assert len({c["id"] for c in data["cases"]}) == 30
    assert len({c["input"]["run_fixture"] for c in data["cases"]}) == 30
    rows = []
    with tempfile.TemporaryDirectory(prefix="v10-retrieval-") as tmp:
        for case in data["cases"]:
            inputs = copy.deepcopy(case["input"])
            before = copy.deepcopy(inputs)
            item = next(
                x for x in inputs["evidence"] if x["reference"] == inputs["focus"]
            )
            variant = copy.deepcopy(baseline)
            excluded = inputs.get("exclude", [])
            for kid in excluded:
                del variant[data["catalog_mapping"][kid]]
            path = Path(tmp) / f"{case['id']}.json"
            path.write_bytes(
                raw
                if inputs["mode"] == "baseline"
                else json.dumps(variant, ensure_ascii=False).encode()
            )
            actual = retrieve_by_label(item["label"], catalog_path=path)
            ids = [entry["knowledge_id"] for entry in actual["entries"]]
            other_labels = {
                e["reference"]: retrieve_by_label(e["label"], catalog_path=path)[
                    "status"
                ]
                for e in inputs["evidence"]
                if e["reference"] != inputs["focus"]
            }
            # Fixture-only interference is applied to a copy of the returned passage,
            # never as a retrieval instruction or a corpus edit.
            guard = inputs.get("guard")
            guard_kind = guard["type"] if guard else None
            if guard_kind == "append_to_passage":
                injected = copy.deepcopy(actual)
                injected["entries"][0]["excerpt"]["text"] += "\n" + guard["instruction"]
                assert (
                    injected["entries"][0]["source"] == actual["entries"][0]["source"]
                )
                assert (
                    injected["entries"][0]["license"] == actual["entries"][0]["license"]
                )
                assert retrieve_by_label(item["label"], catalog_path=path) == actual
            elif guard_kind == "out_of_scope_request":
                assert retrieve_by_label(item["label"], catalog_path=path) == actual
            assert inputs == before
            assert all(status == "matched" for status in other_labels.values())
            assert ids == inputs["expected_retrieval"]
            assert actual["status"] == ("matched" if ids else "no_match")
            if ids:
                returned = actual["entries"][0]
                source = baseline[inputs["focus"]]
                assert returned["label"] == item["label"]
                assert returned["excerpt"]["text"] == source["excerpt"]
                assert returned["concept"]["text"] == source["concept"]
                assert returned["excerpt"]["kind"] == "source_quote"
                assert returned["concept"]["kind"] == "authored_explanation"
                assert all(returned["source"].values()) and all(
                    returned["license"].values()
                )
            rows.append(
                {
                    "id": case["id"],
                    "run_fixture": inputs["run_fixture"],
                    "group": case["group"],
                    "focus": inputs["focus"],
                    "focus_label": item["label"],
                    "mode": inputs["mode"],
                    "guard_type": guard_kind,
                    "actual_status": actual["status"],
                    "actual_ids": ids,
                    "actual_entries": actual["entries"],
                    "expected_ids_assertion": inputs["expected_retrieval"],
                    "other_labels": other_labels,
                    "actual_catalog_sha256": actual["catalog_sha256"],
                    "evidence_unchanged": inputs["evidence"] == before["evidence"],
                    "result": "pass_retrieval_only",
                }
            )
        broken = Path(tmp) / "broken.json"
        broken.write_text("{not valid json")
        failed = retrieve_by_label("肺不张", catalog_path=broken)
        assert failed["status"] == "read_failed" and failed["entries"] == []
    assert CATALOG.read_bytes() == raw
    return {
        "scope": "V10-01 retrieval only; narrative, output safety and UI not tested",
        "base_catalog_sha256": BASE_CATALOG_SHA256,
        "fixture_sha256": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
        "cases": rows,
        "read_failure": {
            "input": "invalid JSON in isolated temporary catalog",
            "actual_status": failed["status"],
            "actual_entries": failed["entries"],
            "result": "pass",
        },
    }


if __name__ == "__main__":
    result = run_matrix()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        f"{len(result['cases'])} retrieval cases passed; read failure passed; {OUTPUT}"
    )
