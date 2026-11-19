"""Audit an E3 reading roster locally. Output aggregate counts only."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ACCEPTANCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ACCEPTANCE / "v0.37"))
from recount_nih import DEMO_ENTRIES, adult_frontal, first_per_patient, sha

# Keep the original exploratory program and its evidence frozen.
SALT = "vision-20261120-weak-exploration/"
LIMIT = 1500
SPLITS = ("development", "test")
LABELS = ("positive", "negative", "indeterminate", "missing")
PROTOCOLS = {"two_independent_adjudication": 2, "designated_three_majority": 3}
ROSTER_FIELDS = ("source", "patient_id", "image", "split")
READING_FIELDS = (*ROSTER_FIELDS[:3], "reader", "role", "finding")


def load_csv(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or sorted(reader.fieldnames) != sorted(fields):
            raise ValueError("unexpected CSV schema")
        rows = []
        for entry in reader:
            if None in entry or any(value is None for value in entry.values()):
                raise ValueError("malformed CSV row")
            rows.append({key: value.strip() for key, value in entry.items()})
        return rows


def frozen_pool(rows, present, previous, count=LIMIT):
    eligible = {
        name for name, row in rows.items()
        if name in present and row["Patient ID"] not in previous
        and adult_frontal(row) and row["View Position"] == "PA"
    }
    indexes = first_per_patient(eligible, rows)
    indexes.sort(key=lambda name: hashlib.sha256((SALT + rows[name]["Patient ID"]).encode()).digest())
    exposed = {rows[name]["Patient ID"] for name in indexes[:count]}
    return eligible, indexes, exposed


def load_nih(data):
    raw = data / "raw/nih-cxr14"
    profile = data / "runs/v015-group-profile-20261012-single"
    meta = raw / "Data_Entry_2017_v2020.csv"
    train = profile / "train-dev/train-dev-manifest.json"
    holdout = profile / "holdout-sealed/holdout-manifest.json"
    pinned = json.loads((ACCEPTANCE / "v0.37/nih-inventory.json").read_text())["sha256"]
    for path, key in [(meta, "source_metadata"), (train, "train_dev_manifest"), (holdout, "holdout_manifest")]:
        if sha(path) != pinned[key]:
            raise ValueError(f"frozen {key} digest mismatch")
    with meta.open(encoding="utf-8-sig", newline="") as file:
        rows = {}
        for row in csv.DictReader(file):
            name = row["Image Index"]
            if name in rows or not row["Patient ID"]:
                raise ValueError("ambiguous NIH index")
            rows[name] = row
    used = json.loads(train.read_bytes())
    exclusions = {
        "training": {rows[Path(entry["image"]).name]["Patient ID"] for entry in used["train"]},
        "selection": {rows[Path(entry["image"]).name]["Patient ID"] for entry in used["dev"]},
        "historical_holdout": {rows[Path(entry["image"]).name]["Patient ID"]
                               for entry in json.loads(holdout.read_bytes())["rows"]},
        "demonstrations": {rows[name]["Patient ID"] for name in DEMO_ENTRIES},
    }
    present = {path.name for path in (raw / "images").iterdir() if path.is_file()}
    eligible, indexes, explored = frozen_pool(rows, present, set().union(*exclusions.values()))
    if len(indexes) != 4937 or len(explored) != LIMIT:
        raise ValueError("frozen exploration population mismatch")
    exclusions["weak_exploration"] = explored
    historical = set().union(*exclusions.values())
    metadata = {
        "anonymous_weak_exploration_excluded": len(explored),
        "residual_adult_pa_index_patients": len(indexes) - len(explored),
        "reference_status": "unavailable",
        "cost_unit": "per eligible index film per independent reading, plus one adjudication when required",
        "minimum_positive_per_split": 200,
        "minimum_negative_per_split": 200,
        "minimum_final_test_patients": 1155,
        "historical_exclusion_counts": {key: len(value) for key, value in exclusions.items()},
    }
    return rows, eligible, historical, metadata


def reference_state(rows, protocol, flow):
    by_reader = defaultdict(set)
    for row in rows:
        by_reader[row["reader"]].add((row["role"], row["finding"]))
    if any(len(votes) != 1 for votes in by_reader.values()):
        flow["conflicting_reader_rows"] += 1
        return "indeterminate"
    votes = [next(iter(ballots)) for ballots in by_reader.values()]
    primary = [label for role, label in votes if role == "primary"]
    adjudication = [label for role, label in votes if role == "adjudicator"]
    expected = PROTOCOLS[protocol]
    if len(primary) < expected or "missing" in primary:
        return "missing"
    if len(primary) != expected or len(adjudication) > 1:
        flow["ambiguous_reader_panel"] += 1
        return "indeterminate"
    if protocol == "designated_three_majority":
        if adjudication:
            flow["ambiguous_reader_panel"] += 1
            return "indeterminate"
        for label in ("positive", "negative"):
            if primary.count(label) >= 2:
                return label
        return "indeterminate"
    if primary[0] == primary[1] and not adjudication:
        return primary[0]
    if primary[0] != primary[1]:
        flow["reader_disagreement"] += 1
        if adjudication and adjudication[0] in ("positive", "negative"):
            flow["resolved_by_adjudication"] += 1
            return adjudication[0]
    return "indeterminate"


def audit(rows, eligible, historical, roster, readings, protocol, audience):
    if audience not in ("development", "custodian"):
        raise ValueError("invalid output audience")
    flow = Counter()
    assigned = defaultdict(set)
    seen = defaultdict(set)
    known = {row["Patient ID"] for row in rows.values()}
    unlinked = set()
    roster_entries = set()
    for entry in roster:
        flow["roster_rows"] += 1
        source, person, image, split = (entry[key] for key in ROSTER_FIELDS)
        if split not in SPLITS:
            raise ValueError("unknown roster split")
        if source == "NIH" and person in known:
            assigned[person].add(split)
        if source != "NIH" or not person or image not in rows or rows[image]["Patient ID"] != person:
            flow["unknown_or_unlinked_roster_rows"] += 1
            if source == "NIH" and person in known:
                unlinked.add(person)
            continue
        token = person, image, split
        if token in roster_entries:
            flow["duplicate_roster_rows"] += 1
            continue
        roster_entries.add(token)
        seen[person].add(image)
    flow["linked_unique_patients"] = len(seen)
    subjects = {split: {} for split in SPLITS}
    for person, assignments in assigned.items():
        if len(assignments) != 1:
            flow["development_test_overlap_patients"] += 1
        elif person in unlinked:
            flow["unlinked_patients"] += 1
        elif person in historical:
            flow["historically_exposed_patients"] += 1
        elif images := (seen[person] & eligible):
            [split] = assignments
            [index] = first_per_patient(images, rows)
            subjects[split][person] = index
            flow["additional_same_patient_roster_images"] += len(seen[person]) - 1
        else:
            flow["no_eligible_index_patients"] += 1
    by_index = defaultdict(list)
    unique_readings = set()
    for entry in readings if readings is not None else ():
        source, person, image, reader, role, finding = (entry[key] for key in READING_FIELDS)
        if audience == "development" and "test" in assigned.get(person, ()):
            raise ValueError("test readings must stay with the custodian")
        if source != "NIH" or not reader or role not in ("primary", "adjudicator") or finding not in LABELS:
            flow["unknown_reading_rows"] += 1
            continue
        split = next((split for split in SPLITS if subjects[split].get(person) == image), None)
        if split is None:
            flow["readings_outside_selected_index"] += 1
            continue
        key = person, image, reader, role, finding
        if key in unique_readings:
            flow["duplicate_reading_rows"] += 1
            continue
        unique_readings.add(key)
        by_index[person].append(entry)
    results = {}
    for split in SPLITS:
        visible = readings is not None and protocol in PROTOCOLS and (split != "test" or audience == "custodian")
        patients = subjects[split]
        counts = Counter(reference_state(by_index[person], protocol, flow) for person in patients) if visible else None
        results[split] = {
            "eligible_unique_patients": len(patients),
            "reference": {label: counts[label] if counts is not None else None for label in LABELS},
            "additional_minimum": {label: max(0, 200-counts[label]) if counts is not None else None
                                   for label in ("positive", "negative")},
        }
    return {"patient_flow": dict(sorted(flow.items())), "splits": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nih_root", type=Path)
    parser.add_argument("--roster", type=Path)
    parser.add_argument("--readings", type=Path)
    parser.add_argument("--protocol", default="unknown")
    parser.add_argument("--audience", choices=("development", "custodian"), default="development")
    args = parser.parse_args()
    if args.readings and not args.roster:
        parser.error("--readings requires --roster")
    try:
        rows, presence, history, metadata = load_nih(args.nih_root)
        result = {"frozen_nih": metadata, "splits": {
            split: {"eligible_unique_patients": None, "reference": dict.fromkeys(LABELS),
                    "additional_minimum": dict.fromkeys(("positive", "negative"))}
            for split in SPLITS
        }}
        if args.roster:
            result.update(audit(
                rows, presence, history, load_csv(args.roster, ROSTER_FIELDS),
                load_csv(args.readings, READING_FIELDS) if args.readings else None,
                args.protocol, args.audience,
            ))
            if args.readings:
                metadata["reference_status"] = "declared_protocol" if args.protocol in PROTOCOLS else "unknown_protocol"
    except (OSError, ValueError, KeyError) as exc:
        # Input locations and row contents stay private.
        parser.exit(2, f"Audit input could not be verified ({type(exc).__name__}).\n")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
