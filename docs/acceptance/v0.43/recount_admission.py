"""Recount E3 candidate attrition without opening images or expert labels."""

import argparse
import json
import os
import re
import sys
from pathlib import Path

ACCEPTANCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ACCEPTANCE / "v0.41"))
from e3_audit import LABELS, PROTOCOLS, SPLITS, audit, first_per_patient, load_nih, sha

OLD_RUN = "runs/final-20260920-mps-v2-001"
BENCHMARK = "runs/benchmark-20260920-mps-v2"
INPUTS = {
    "legacy_model": f"{OLD_RUN}/final.manifest.json",
    "legacy_validation_report": f"{OLD_RUN}/final.evaluation.json",
    "legacy_official_report": f"{OLD_RUN}/official-test.evaluation.json",
    "legacy_split_summary": "derived/nih-cxr14-split-summary.json",
    "legacy_split": "derived/nih-cxr14-split-manifest.json",
    "legacy_official_list": "raw/nih-cxr14/test_list.txt",
    "benchmark_split": f"{BENCHMARK}/benchmark-split.json",
    "benchmark_model": f"{BENCHMARK}/batch-16/profile.manifest.json",
    "benchmark_report": f"{BENCHMARK}/batch-16/profile.evaluation.json",
}
# The official test is a separate post-training report. Its Run and weight
# identity are independently checked below.
OFFICIAL_SHA = "2d4d41360d05f78ab7db909a7a0e64883c1def9a1128250b104e147a9eb56263"
READER_FILES = ("test_individual_readers.csv", "test_labels.csv")
SKIP_DIRECTORIES = {
    ".git", ".cache", ".venv", "node_modules", "site-packages", "__pycache__",
    "env", "envs", "images", "private-images",
}
DATA_SUFFIXES = {".csv", ".tsv", ".json", ".jsonl", ".txt", ".parquet", ".zip", ".gz", ".pdf"}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def metric_support(report, entries, labels):
    if report["labels"] != labels or set(report["metrics"]) != set(labels):
        return False
    for index, label in enumerate(labels):
        counts = report["metrics"][label]
        positive = sum(entry["targets"][index] for entry in entries)
        if (counts["positive_count"], counts["negative_count"]) != (positive, len(entries) - positive):
            return False
    return True


def image_names(entries, rows):
    names = {Path(entry["image"]).name for entry in entries}
    require(len(names) == len(entries) and names <= rows.keys(), "legacy manifest image linkage")
    return names


def historical_intersection(root, rows, candidates):
    paths = {key: root / value for key, value in INPUTS.items()}
    digests = {key: sha(path) for key, path in paths.items()}
    payloads = {key: json.loads(path.read_bytes()) for key, path in paths.items() if key != "legacy_official_list"}
    summary = payloads["legacy_split_summary"]
    model = payloads["legacy_model"]
    validation = payloads["legacy_validation_report"]
    official = payloads["legacy_official_report"]
    split = payloads["legacy_split"]
    official_names = set(paths["legacy_official_list"].read_text().splitlines())
    benchmark = payloads["benchmark_split"]
    benchmark_model = payloads["benchmark_model"]
    require(
        model["split_summary_sha256"] == digests["legacy_split_summary"]
        and model["evaluation_report_sha256"] == digests["legacy_validation_report"]
        and summary["manifest_sha256"] == digests["legacy_split"]
        and summary["test_list_sha256"] == digests["legacy_official_list"]
        and summary["metadata_sha256"] == sha(root / "raw/nih-cxr14/Data_Entry_2017_v2020.csv"),
        "legacy source chain",
    )
    require(
        digests["legacy_official_report"] == OFFICIAL_SHA
        and official["evaluation_split"] == "official_test"
        and official["run_id"] == model["run_id"]
        and official["weights_sha256"] == model["weights_sha256"]
        and official_names == image_names(split["test"], rows)
        and metric_support(official, split["test"], split["labels"])
        and metric_support(validation, split["validation"], split["labels"]),
        "legacy evaluation support",
    )
    require(
        benchmark_model["split_summary_sha256"] == digests["benchmark_split"]
        and benchmark_model["evaluation_report_sha256"] == digests["benchmark_report"]
        and metric_support(payloads["benchmark_report"], benchmark["validation"], benchmark["labels"]),
        "historical benchmark chain",
    )
    cohorts = {
        "legacy_validation": image_names(split["validation"], rows),
        "legacy_official_test": official_names,
        "benchmark_validation": image_names(benchmark["validation"], rows),
    }
    overlaps = {
        key: candidates & {rows[name]["Patient ID"] for name in names}
        for key, names in cohorts.items()
    }
    excluded = set().union(*overlaps.values())
    return {
        "sha256": digests,
        "input_paths_relative_to_data_root": INPUTS,
        "per_label_report_support_matches_manifests": True,
        "evaluation_image_counts": {key: len(names) for key, names in cohorts.items()},
        "candidate_overlap_patients": {key: len(people) for key, people in overlaps.items()},
        "legacy_validation_and_official_overlap": len(overlaps["legacy_validation"] & overlaps["legacy_official_test"]),
        "benchmark_extra_patients": len(overlaps["benchmark_validation"] - overlaps["legacy_validation"]
                                        - overlaps["legacy_official_test"]),
        "excluded_unique_patients": len(excluded),
        "residual_after_additional_verified_evaluations": len(candidates - excluded),
    }


def reference_inventory(*roots):
    result = {}
    for name, root in roots:
        if not root.is_dir():
            raise ValueError("reference search root unavailable")
        hits = dict.fromkeys(READER_FILES, 0)
        hits.update(nih_all_findings_named_artifacts=0, vindr_named_artifacts=0)
        for _, directories, files in os.walk(root):
            directories[:] = [d for d in directories if d.casefold() not in SKIP_DIRECTORIES]
            for directory in directories:
                if "vindrcxr" in re.sub(r"[^a-z0-9]", "", directory.casefold()):
                    hits["vindr_named_artifacts"] += 1
            for filename in files:
                lower = filename.casefold()
                if lower in READER_FILES:
                    hits[lower] += 1
                if Path(lower).suffix not in DATA_SUFFIXES:
                    continue
                stem = re.sub(r"[^a-z0-9]", "", lower)
                hits["nih_all_findings_named_artifacts"] += int("allfindings" in stem)
                hits["vindr_named_artifacts"] += int("vindrcxr" in stem)
        result[name] = hits
    return result


def blind_fixture():
    rows = {
        name: {"Patient ID": person, "Follow-up #": followup}
        for name, person, followup in (
            ("chosen", "a", "0"), ("later", "a", "1"), ("exposed", "b", "0"),
            ("overlap", "c", "0"), ("sealed", "d", "0"),
        )
    }
    roster = [
        {"source": source, "patient_id": person, "image": image, "split": split}
        for source, person, image, split in (
            ("NIH", "a", "chosen", "development"), ("NIH", "a", "later", "development"),
            ("NIH", "b", "exposed", "development"), ("NIH", "c", "overlap", "development"),
            ("NIH", "c", "overlap", "test"), ("NIH", "d", "sealed", "test"),
            ("VinDr-CXR", "unknown", "unlinked", "test"),
        )
    ]
    readings = [
        {"source": "NIH", "patient_id": "a", "image": "chosen", "reader": "one", "role": "primary", "finding": "invalid"}
    ]
    protocol = next(iter(PROTOCOLS))
    dev = audit(rows, set(rows), {"b"}, roster, readings, protocol, "development")
    require(
        dev["splits"]["development"]["reference"]["missing"] == 1
        and all(value is None for value in dev["splits"]["test"]["reference"].values())
        and all(dev["patient_flow"][key] == 1 for key in (
            "additional_same_patient_roster_images", "historically_exposed_patients",
            "development_test_overlap_patients", "unknown_or_unlinked_roster_rows", "unknown_reading_rows",
        )),
        "synthetic blind fixture",
    )
    sealed = readings + [
        {"source": "NIH", "patient_id": "d", "image": "sealed", "reader": reader, "role": "primary", "finding": "positive"}
        for reader in ("one", "two")
    ]
    custodian = audit(rows, set(rows), {"b"}, roster, sealed, protocol, "custodian")
    require(custodian["splits"]["test"]["reference"]["positive"] == 1, "synthetic custodian aggregate")
    try:
        audit(rows, set(rows), {"b"}, roster, sealed, protocol, "development")
    except ValueError as exc:
        require(str(exc) == "test readings must stay with the custodian", "unexpected synthetic guard")
        return {"aggregate": dev, "custodian_test_aggregate": custodian["splits"]["test"],
                "developer_rejects_test_rows": True}
    raise ValueError("synthetic blind guard missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nih_root", type=Path)
    parser.add_argument("storage", type=Path)
    args = parser.parse_args()
    rows, eligible, historical, frozen = load_nih(args.nih_root)
    remaining = {name for name in eligible if rows[name]["Patient ID"] not in historical}
    candidates = {rows[name]["Patient ID"] for name in first_per_patient(remaining, rows)}
    require(len(candidates) == frozen["residual_adult_pa_index_patients"], "residual cohort mismatch")
    frozen_digests = json.loads((ACCEPTANCE / "v0.37/nih-inventory.json").read_text())["sha256"]
    legacy = historical_intersection(args.nih_root, rows, candidates)
    reference = reference_inventory(("data_root", args.nih_root), ("vision_storage", args.storage))
    require(not any(count for hits in reference.values() for count in hits.values()), "reference candidates require review")
    result = {
        "frozen": {
            **frozen, "input_sha256": {key: frozen_digests[key] for key in
                                      ("source_metadata", "train_dev_manifest", "holdout_manifest")},
            "adult_pa_images_before_exploration_exclusion": len(eligible),
            "adult_pa_images_after_exploration_exclusion": len(remaining),
            "additional_same_patient_images_after_exploration_exclusion": len(remaining) - len(candidates),
        },
        "additional_legacy_evaluations": legacy,
        "reference_discovery": reference,
        "admission": {split: {"verified_eligible_patients": 0, "reference": dict.fromkeys(LABELS)}
                      for split in SPLITS},
        "synthetic_only": blind_fixture(),
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
