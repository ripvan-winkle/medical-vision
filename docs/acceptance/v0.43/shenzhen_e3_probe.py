"""Shenzhen positive-image exploration. Only aggregate results go to stdout."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / "storage/v43-shenzhen"
OFFICIAL = "https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/Shenzhen-Hospital-CXR-Set/"
STATS_SHA = "bdfe65c44ec5d8a8f4a9843f9dac727bac7b6ced57e9518be957d15206283be5"
HOLDOUT_SHA = "1934117f9e7731bfc3c7ce4b24b419d057822686ca192dfb30535f63e6b6d120"
NAME = re.compile(r"CHNCXR_(\d{4})_1\.png")
AGE = re.compile(r"(?:age\s*[:=]?\s*)?(\d{1,3})\s*(years?|yrs?|y|months?|mos?|m|days?|d)\b", re.IGNORECASE)
VIEW = re.compile(r"^\s*(?:view(?: position)?|projection)\s*[:=]\s*(PA|AP|frontal)\s*\.?\s*$", re.IGNORECASE | re.MULTILINE)
BINS = ("[0,0.2)", "[0.2,0.5)", "[0.5,1]")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fetch(relative, file, cap, online):
    if file.is_file():
        return file.read_bytes()
    if not online:
        return None
    try:
        with build_opener(NoRedirect()).open(OFFICIAL + relative, timeout=25) as response:
            raw = response.read(cap + 1)
        if not raw or len(raw) > cap:
            return None
        partial = file.with_suffix(file.suffix + ".part")
        partial.write_bytes(raw)
        partial.replace(file)
        return raw
    except (URLError, TimeoutError, OSError):
        return None


def csv_rows(raw):
    return list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))


def candidates(stats, holdout):
    # Validate IDs and exclude by file name and source group before reading E3 fields.
    source = {row["imagename"]: row for row in csv_rows(stats)}
    if len(source) != 336 or not all(NAME.fullmatch(name) for name in source):
        raise ValueError("unexpected official statistics roster")
    sealed = [row for row in csv_rows(holdout) if row["partition"] == "holdout"
              and row["source_dataset"] == "NLM Shenzhen Hospital CXR Set"]
    files = {Path(row["source_path"]).name for row in sealed}
    groups = {row["group_key"]: re.fullmatch(r"CHNCXR_(\d{4})_[01]\.png", Path(row["source_path"]).name)
              for row in sealed}
    if len(sealed) != 35 or len(files) != 35 or len(groups) != 35 or not all(
        key.startswith("nlm-shenzhen-group-") and match for key, match in groups.items()
    ):
        raise ValueError("unexpected Shenzhen holdout")
    prefixes = {match[1] for match in groups.values()}
    if len(prefixes) != 35:
        raise ValueError("unexpected Shenzhen holdout patient prefixes")
    by_file = source.keys() & files
    by_group = {name for name in source if NAME.fullmatch(name)[1] in prefixes}
    if by_file != by_group or len(by_file) != 13:
        raise ValueError("Shenzhen holdout linkage changed")
    remaining = [(name, int(source[name]["Pleural_Effusion"])) for name in sorted(source.keys() - by_file)]
    if any(regions < 0 for _, regions in remaining):
        raise ValueError("invalid region count")
    return remaining


def classify(raw):
    if raw is None:
        return "age_unknown", "record_unavailable"
    content = raw.decode("utf-8-sig", errors="replace")
    # The official release describes age in its demographic line. Never mine
    # clinical narrative numbers or common radiology abbreviations as metadata.
    demographic = next((line for line in content.splitlines() if line.strip()), "")
    age = AGE.findall(demographic)
    if len(age) != 1:
        age_status = "age_unknown"
    else:
        value, unit = age[0]
        number = int(value)
        if unit.lower().startswith("y") and number <= 120:
            age_status = "adult" if number >= 18 else "minor"
        elif (unit.lower().startswith("m") and number < 216
              or unit.lower().startswith("d") and number <= 999):
            age_status = "minor"
        else:
            age_status = "age_unknown"
    views = {value.upper() for value in VIEW.findall(content)}
    if len(views) > 1:
        return age_status, "projection_conflict"
    return age_status, next(iter(views)) if views else "projection_unverified"


def summarize(records, file_digests, args):
    stat = Counter(row["state"] for row in records)
    positives = [row for row in records if row["regions"] > 0]
    flow = Counter(row["state"] for row in positives)
    branches = {}
    for branch in ("adult_pa", "adult_frontal_pa_unverified"):
        selected = [row for row in positives if row["state"] == branch]
        scored = [row["score"] for row in selected if "score" in row]
        bins = Counter(dict.fromkeys(BINS, 0))
        for score in scored:
            bins[BINS[0 if score < 0.2 else 1 if score < 0.5 else 2]] += 1
        branches[branch] = {
            "marked_positive_images": len(selected), "scored": len(scored),
            "bins": dict(bins), "not_scored": dict(Counter(row["status"] for row in selected if "score" not in row)),
        }
    canonical = json.dumps(file_digests, sort_keys=True, separators=(",", ":")).encode()
    return {
        "source_images": 336, "holdout_file_and_group_overlap": 13, "holdout_total": 35,
        "remaining_images": len(records), "screened_metadata": dict(stat),
        "remaining_marked_positive_images": len(positives),
        "remaining_marked_regions": sum(row["regions"] for row in positives),
        "without_marked_region_reference_unverified": len(records) - len(positives),
        "marked_positive_metadata_flow": dict(flow), "branches": branches,
        "official_reads_available": sum(row["clinical_sha256"] is not None for row in records),
        "combined_input_inventory_sha256": digest(canonical),
        "stats_sha256": STATS_SHA, "holdout_sha256": HOLDOUT_SHA,
        "model": "v0.15-five-label-cnn-v2", "preprocessing": "grayscale-bilinear-224-div255-v1",
        "model_manifest_sha256": args.manifest_sha, "model_weights_sha256": args.weights_sha,
        "torch_version": args.torch_version, "pillow_version": args.pillow_version,
        "cv_worker_sha256": digest((ROOT / "scripts/probes/v03/cv_worker.py").read_bytes()),
        "formal_development_and_test": [0, 0],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="retrieve missing necessary files from NLM only")
    parser.add_argument("--metadata-only", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    PRIVATE.mkdir(exist_ok=True)
    reads, images = PRIVATE / "clinical", PRIVATE / "images"
    for folder in (reads, images):
        folder.mkdir(exist_ok=True)
    stat = fetch("Annotations/Statistics_ShenzhenDataset.csv", PRIVATE / "statistics.csv", 30_000, args.download)
    holdout = (ROOT.parent / "medical-imaging/data/input-type-exploration/manifest.csv").read_bytes()
    if stat is None or digest(stat) != STATS_SHA or digest(holdout) != HOLDOUT_SHA:
        raise ValueError("frozen input fingerprint mismatch")
    roster = candidates(stat, holdout)
    sys.path.insert(0, str(ROOT / "scripts/probes/v03"))
    import torch
    from cv_worker import MANIFEST_SHA, WEIGHTS_SHA, run_cv
    from PIL import Image, UnidentifiedImageError
    from PIL import __version__ as pillow_version

    args.manifest_sha, args.weights_sha = MANIFEST_SHA, WEIGHTS_SHA
    args.torch_version, args.pillow_version = torch.__version__, pillow_version
    torch.set_num_threads(3)

    def metadata(entry):
        name, regions = entry
        filename = Path(name).with_suffix(".txt").name
        raw = fetch("ClinicalReadings/" + filename, reads / filename, 8192, args.download)
        age, view = classify(raw)
        if age != "adult":
            state = age
        elif view == "PA":
            state = "adult_pa"
        elif view == "AP":
            state = "adult_ap_excluded"
        elif view == "projection_conflict":
            state = "adult_projection_conflict_excluded"
        else:
            state = "adult_frontal_pa_unverified"
        return {"image": name, "regions": regions, "state": state, "view": view,
                "clinical_sha256": digest(raw) if raw is not None else None}

    with ThreadPoolExecutor(max_workers=8) as workers:
        records = list(workers.map(metadata, roster))
    if not args.metadata_only:
        model = ROOT.parent / "medical-imaging-data/runs/v015-final-20261012-001-output"
        selected = [row for row in records if row["regions"] > 0
                    and row["state"] in ("adult_pa", "adult_frontal_pa_unverified")]

        def fetch_image(row):
            name = row["image"]
            return fetch("CXR_png/" + name, images / name, 24_000_000, args.download)

        with ThreadPoolExecutor(max_workers=6) as workers:
            available = list(workers.map(lambda row: fetch_image(row) is not None, selected))
        for row, exists in zip(selected, available, strict=True):
            if not exists:
                row["status"] = "png_unavailable" if args.download else "png_not_cached"
                continue
            name = row["image"]
            raw = (images / name).read_bytes()
            row["png_sha256"] = digest(raw)
            try:
                with Image.open(images / name) as img:
                    if img.format != "PNG":
                        raise ValueError("not PNG")
                    img.verify()
                with Image.open(images / name) as img:
                    img.load()
            except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
                row["status"] = "png_decode_failed"
                continue
            result = run_cv(model / "final.manifest.json", model / "final.weights.pt",
                            images / name, MANIFEST_SHA, WEIGHTS_SHA, row["png_sha256"])
            score = result["scores"][2]
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError("invalid E3 model output")
            row.update(score=score, status="scored")
    for row in records:
        row.setdefault("status", "not_selected")
    file_digests = [[row["image"], row["clinical_sha256"], row.get("png_sha256")] for row in records]
    aggregate = summarize(records, file_digests, args)
    (PRIVATE / ("metadata.json" if args.metadata_only else "private-results.json")).write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(aggregate, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
