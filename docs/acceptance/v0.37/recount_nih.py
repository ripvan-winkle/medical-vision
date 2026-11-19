"""Reproduce the NIH inventory using metadata and file presence only."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


LABELS = ("Atelectasis", "Cardiomegaly", "Effusion", "Pneumothorax", "Mass")
DEMO_ENTRIES = (
    "00012188_000.png", "00000019_000.png", "00000073_000.png",
    "00000258_000.png", "00001075_000.png",
)
EXPECTED_MANIFEST = "977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finding_counts(label_sets, label):
    counts = {"listed": 0, "not_listed": 0, "missing": 0}
    for findings in label_sets:
        if findings is None:
            counts["missing"] += 1
        else:
            key = "listed" if label in findings else "not_listed"
            counts[key] += 1
    return counts


def count_rows(names, rows, present):
    patient_findings = defaultdict(list)
    for name in names:
        row = rows[name]
        patient_findings[row["Patient ID"]].append(row["findings"])
    return {
        "images": len(names),
        "patients": len(patient_findings),
        "filenames_present": sum(name in present for name in names),
        "views": dict(Counter(rows[name]["View Position"] or "missing" for name in names)),
        "image_weak_labels": {
            label: finding_counts((rows[name]["findings"] for name in names), label)
            for label in LABELS
        },
        "patient_any_listed": {
            label: sum(any(f is not None and label in f for f in items)
                       for items in patient_findings.values())
            for label in LABELS
        },
        "patient_all_finding_fields_missing": sum(
            all(f is None for f in items) for items in patient_findings.values()
        ),
    }


def adult_frontal(row):
    age = row["Patient Age"].strip()
    return row["View Position"] in {"PA", "AP"} and age.isdigit() and 18 <= int(age) <= 120


def first_per_patient(names, rows):
    index_image = {}
    for name in sorted(names, key=lambda name: (int(rows[name]["Follow-up #"]), name)):
        index_image.setdefault(rows[name]["Patient ID"], name)
    return list(index_image.values())


def inventory(root):
    dataset = root / "raw/nih-cxr14"
    cohort = root / "runs/v015-group-profile-20261012-single"
    model = root / "runs/v015-final-20261012-001-output/final.manifest.json"
    paths = {
        "model_manifest": model,
        "source_metadata": dataset / "Data_Entry_2017_v2020.csv",
        "split_summary": cohort / "train-dev/split-summary.json",
        "train_dev_manifest": cohort / "train-dev/train-dev-manifest.json",
        "holdout_manifest": cohort / "holdout-sealed/holdout-manifest.json",
    }
    digests = {name: sha(path) for name, path in paths.items()}
    summary = json.loads(paths["split_summary"].read_bytes())
    model_info = json.loads(model.read_bytes())
    assert digests["model_manifest"] == EXPECTED_MANIFEST
    assert digests["split_summary"] == model_info["split_summary_sha256"]
    for name in ("source_metadata", "train_dev_manifest", "holdout_manifest"):
        assert digests[name] == summary[name + "_sha256"]
    assert tuple(model_info["labels"]) == LABELS

    rows = {}
    with paths["source_metadata"].open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            name = row["Image Index"]
            findings = row["Finding Labels"].strip()
            assert name not in rows and row["Patient ID"]
            rows[name] = {**row, "findings": set(findings.split("|")) if findings else None}
    present = {path.name for path in (dataset / "images").iterdir() if path.is_file()}
    train_dev = json.loads(paths["train_dev_manifest"].read_bytes())
    subsets = {
        "train": train_dev["train"],
        "development_seen": train_dev["dev"],
        "holdout_seen": json.loads(paths["holdout_manifest"].read_bytes())["rows"],
    }
    observed = {}
    patients = {}
    for key, entries in subsets.items():
        names = [Path(entry["image"]).name for entry in entries]
        assert len(names) == len(set(names)) and all(name in rows for name in names)
        observed[key] = count_rows(names, rows, present)
        patients[key] = {rows[name]["Patient ID"] for name in names}
        observed[key]["manifest_target_agreement"] = sum(
            rows[name]["findings"] is not None
            and entry["targets"] == [int(label in rows[name]["findings"]) for label in LABELS]
            for name, entry in zip(names, entries, strict=True)
        )

    excluded = set().union(*patients.values(), (rows[name]["Patient ID"] for name in DEMO_ENTRIES))
    remaining_images = [name for name, row in rows.items() if row["Patient ID"] not in excluded]
    eligible_pool = [name for name in remaining_images if name in present and adult_frontal(rows[name])]
    pa_pool = [name for name in eligible_pool if rows[name]["View Position"] == "PA"]
    return {
        "sha256": digests,
        "full_metadata": count_rows(list(rows), rows, present),
        "historical": observed,
        "historical_pairwise_patient_overlaps": {
            f"{a}/{b}": len(patients[a] & patients[b]) for a, b in combinations(patients, 2)
        },
        "historical_plus_demo_excluded_patients": len(excluded),
        "residual_metadata": count_rows(remaining_images, rows, present),
        "residual_present_adult_frontal": count_rows(eligible_pool, rows, present),
        "residual_frontal_index_images": count_rows(first_per_patient(eligible_pool, rows), rows, present),
        "residual_present_adult_pa": count_rows(pa_pool, rows, present),
        "residual_pa_index_images": count_rows(first_per_patient(pa_pool, rows), rows, present),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("medical_imaging_data", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.medical_imaging_data), indent=2, sort_keys=True))
