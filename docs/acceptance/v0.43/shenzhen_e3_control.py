"""Frozen same-site Shenzhen comparison; stdout contains aggregate data only."""
import argparse
import json
import math
import os
import random
import re
import statistics
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shenzhen_e3_probe import (
    BINS,
    HOLDOUT_SHA,
    ROOT,
    STATS_SHA,
    candidates,
    classify,
    csv_rows,
    digest,
    fetch,
)
from shenzhen_e3_probe import PRIVATE as POSITIVE_DIR

WORK = ROOT / "storage/v43-shenzhen-control"
CXR = re.compile(r"CHNCXR_(\d{4})_([01])\.(?:png|txt)")
ORDER = "vision-e3-control-v1/"
POSITIVE_SCORE_CACHE_SHA = "8d2bf24adca8d096c97ab05b6789efe4a70fb0c1a062841625dcf71c71768baf"
NORMAL = {"normal", "normal chest"}
FLUID = re.compile(r"effus\w*|pleural\s+fluid|hydrothorax|hydropneumothorax|积液", re.IGNORECASE)
DENIAL = re.compile(
    r"\b(?:no(?: evidence of)?|without)\s+(?:(?:bilateral|left|right|visible|pleural)\s+)*"
    r"(?:effusions?|fluid|hydrothorax)\b", re.IGNORECASE
)
UNCERTAIN = re.compile(
    r"\b(?:possible|possibly|probable|suspect\w*|suggest\w*|cannot|could|rule out|versus|vs|"
    r"question\w*|uncertain|no significant|no definite)\b", re.IGNORECASE
)
VIEW_LINE = re.compile(r"(?:view(?: position)?|projection)\s*[:=]", re.IGNORECASE)
INDEX_NAME = re.compile(rb"CHNCXR_\d{4}_0\.txt")


def require(condition, label):
    if not condition:
        raise ValueError(label)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def save(name, value):
    target = WORK / name
    partial = target.with_suffix(".part")
    partial.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    partial.replace(target)


def registry(online):
    index = fetch("ClinicalReadings/index.html", WORK / "clinical-index.html", 600_000, online)
    require(index is not None, "missing official clinical index")
    names = sorted({token.decode() for token in INDEX_NAME.findall(index)})
    require(len(names) == 326 and len({CXR.fullmatch(name)[1] for name in names}) == 326,
            "unexpected normal frame")
    hold = (ROOT.parent / "medical-imaging/data/input-type-exploration/manifest.csv").read_bytes()
    stats = (POSITIVE_DIR / "statistics.csv").read_bytes()
    require(digest(hold) == HOLDOUT_SHA and digest(stats) == STATS_SHA, "source fingerprint mismatch")
    original = [row for row in csv_rows(hold) if row["source_dataset"] == "NLM Shenzhen Hospital CXR Set"]
    require(all(CXR.fullmatch(Path(row["source_path"]).name) for row in original), "invalid history link")
    sealed = {CXR.fullmatch(Path(row["source_path"]).name)[1] for row in original if row["partition"] == "holdout"}
    require(len(sealed) == 35, "holdout changed")
    prior = {CXR.fullmatch(Path(row["source_path"]).name)[1] for row in original if row["partition"] != "holdout"}
    # Approved Vision example paths are checked without reading image pixels.
    sample_manifest = json.loads((ROOT / "data/samples/approved/manifest.json").read_bytes())
    prior.update(match[1] for entry in sample_manifest
                 if (match := CXR.fullmatch(Path(entry["path"]).name)))
    previous = candidates(stats, hold)
    previous_groups = {CXR.fullmatch(name)[1] for name, _ in previous}
    require(not previous_groups & sealed, "historical reading set intersects holdout")
    previous_groups.update(prior)
    return names, sealed, previous_groups, digest(index), previous


def body(raw):
    if raw is None:
        return ""
    lines = [line.strip() for line in raw.decode("utf-8-sig", errors="replace").splitlines() if line.strip()]
    return " ".join(line for line in lines[1:] if not VIEW_LINE.match(line)).strip()


def e3_status(narrative, marked=False):
    if not narrative:
        return "unknown"
    mentions = list(FLUID.finditer(narrative))
    if not mentions:
        return "not_mentioned"
    if UNCERTAIN.search(narrative):
        return "unknown"
    negatives = list(DENIAL.finditer(narrative))
    # A negative expression must cover its mention in the same statement.
    outcomes = {"negative" if any(span.start() <= hit.start() < span.end() for span in negatives)
                else "positive" for hit in mentions}
    if len(outcomes) != 1 or marked and "negative" in outcomes:
        return "conflict"
    return outcomes.pop()


def screen(online):
    names, sealed, prior, index_sha, previous = registry(online)
    clinical = WORK / "clinical"
    clinical.mkdir(exist_ok=True)
    excluded = Counter()
    eligible = []
    for name in names:
        group = CXR.fullmatch(name)[1]
        if group in sealed:
            excluded["original_holdout"] += 1
        elif group in prior:
            excluded["other_known_history"] += 1
        else:
            eligible.append((name, group))

    def review(item):
        name, group = item
        raw = fetch("ClinicalReadings/" + name, clinical / name, 8192, online)
        narrative = body(raw)
        age, view = classify(raw)
        normalized = " ".join(narrative.casefold().split()).rstrip(" .!?。！？")
        if raw is None:
            state = "clinical_unavailable"
        elif age != "adult":
            state = age
        elif view in {"AP", "projection_conflict"}:
            state = "adult_ap_excluded" if view == "AP" else "adult_projection_conflict_excluded"
        elif normalized not in NORMAL:
            state = "empty_body" if not normalized else "not_explicit_normal"
        else:
            state = "adult_pa" if view == "PA" else "adult_frontal_pa_unverified"
        return {"group": group, "image": Path(name).with_suffix(".png").name, "state": state,
                "age": age, "view": view, "e3": e3_status(narrative),
                "clinical_sha256": digest(raw) if raw else None}

    with ThreadPoolExecutor(max_workers=10) as workers:
        rows = list(workers.map(review, eligible))
    old = []
    for image, regions in previous:
        raw = (POSITIVE_DIR / "clinical" / Path(image).with_suffix(".txt").name).read_bytes()
        narrative = body(raw)
        status = e3_status(narrative, regions > 0)
        old.append({"image": image, "regions": regions, "narrative_status": status,
                    "clinical_sha256": digest(raw), "mentioned": bool(FLUID.search(narrative))})
    shortlisted = sorted(
        (row for row in rows if row["state"] in ("adult_pa", "adult_frontal_pa_unverified")),
        key=lambda row: (digest((ORDER + row["group"]).encode()), row["group"]),
    )[:88]
    require(len({row["group"] for row in shortlisted}) == len(shortlisted), "duplicate sampled groups")
    roster = [{"group": row["group"], "image": row["image"], "state": row["state"],
               "clinical_sha256": row["clinical_sha256"]} for row in shortlisted]
    envelope = {"version": ORDER, "controls": roster}
    roster_sha = digest(canonical(envelope))
    frozen = WORK / "frozen-sample.json"
    if frozen.is_file():
        require(json.loads(frozen.read_text()) == envelope, "frozen sample changed")
    else:
        require(all(row["clinical_sha256"] for row in rows), "finish clinical fetch before freezing sample")
        save("frozen-sample.json", envelope)
    save("screen-private.json", rows)
    save("old-report-review-private.json", old)
    return rows, old, roster, {
        "official_frame": len(names), "official_index_sha256": index_sha, "excluded_before_reading": dict(excluded),
        "screen_flow": dict(Counter(row["state"] for row in rows)),
        "normal_frame_clinical_sha256": digest(canonical([[r["group"], r["clinical_sha256"]] for r in rows])),
        "old_report_clinical_sha256": digest(canonical([[r["image"], r["clinical_sha256"]] for r in old])),
        "frozen_sample_sha256": roster_sha, "frozen_sample_count": len(roster),
        "normal_frame_after_history": len(rows),
        "normal_frame_narrative_e3": dict(Counter(row["e3"] for row in rows)),
        "prior_323_report_narrative_e3": dict(Counter(row["narrative_status"] for row in old)),
        "prior_report_text_mentions": sum(row["mentioned"] for row in old),
        "prior_marked_region_report_narrative_e3": dict(Counter(row["narrative_status"] for row in old if row["regions"])),
        "prior_no_marked_region_report_narrative_e3": dict(
            Counter(row["narrative_status"] for row in old if not row["regions"])
        ),
    }


def score_summary(values):
    bands = dict.fromkeys(BINS, 0)
    for score in values:
        require(math.isfinite(score) and 0 <= score <= 1, "invalid raw score")
        bands[BINS[0 if score < .2 else 1 if score < .5 else 2]] += 1
    return {"scored": len(values), "bins": bands,
            "proportions": {label: value / len(values) if values else None for label, value in bands.items()},
            "median": statistics.median(values) if values else None}


def win_rate(positive, control):
    ordered = sorted(control)
    doubled = sum(bisect_left(ordered, s) + bisect_right(ordered, s) for s in positive)
    return doubled / (2 * len(positive) * len(control))


def bootstrap(positive, control):
    if not positive or not control:
        return None
    rng = random.Random(3703)
    draws = sorted(win_rate(rng.choices(positive, k=len(positive)), rng.choices(control, k=len(control)))
                   for _ in range(2000))

    def percentile(p):
        position = p * (len(draws) - 1)
        low, high = math.floor(position), math.ceil(position)
        return draws[low] + (position - low) * (draws[high] - draws[low])

    return {"estimate": win_rate(positive, control), "percentile_95": [percentile(.025), percentile(.975)],
            "resamples": len(draws), "seed": 3703}


def run_comparison(rows, old, roster, online):
    sys.path.insert(0, str(ROOT / "scripts/probes/v03"))
    import torch
    from cv_worker import MANIFEST_SHA, WEIGHTS_SHA, run_cv
    from PIL import Image

    score_bytes = (POSITIVE_DIR / "private-results.json").read_bytes()
    require(digest(score_bytes) == POSITIVE_SCORE_CACHE_SHA, "positive score cache changed")
    old_result = json.loads(score_bytes)
    pin = json.loads((Path(__file__).parent / "shenzhen-e3-aggregate.json").read_bytes())
    actual = [[item["image"], item["clinical_sha256"], item.get("png_sha256")] for item in old_result]
    require(digest(canonical(actual)) == pin["combined_input_inventory_sha256"], "positive source inventory drift")
    expect = {item["image"]: (item["regions"], item["clinical_sha256"]) for item in old}
    require(len(old_result) == len(expect) and
            {item["image"]: (item["regions"], item["clinical_sha256"]) for item in old_result} == expect,
            "historical report/positive case drift")
    model_root = ROOT.parent / "medical-imaging-data/runs/v015-final-20261012-001-output"
    manifest, weights = model_root / "final.manifest.json", model_root / "final.weights.pt"
    require(digest(manifest.read_bytes()) == MANIFEST_SHA == pin["model_manifest_sha256"] and
            digest(weights.read_bytes()) == WEIGHTS_SHA == pin["model_weights_sha256"],
            "frozen model mismatch")
    worker_sha = digest((ROOT / "scripts/probes/v03/cv_worker.py").read_bytes())
    require(worker_sha == pin["cv_worker_sha256"], "frozen CV worker mismatch")
    positive = [item for item in old_result if item["state"] == "adult_frontal_pa_unverified" and "score" in item]
    require(len(positive) == 44 and all(item["regions"] > 0 and
            digest((POSITIVE_DIR / "images" / item["image"]).read_bytes()) == item["png_sha256"]
            for item in positive), "frozen positive PNG mismatch")
    positives = [item["score"] for item in positive]
    require(score_summary(positives)["bins"] == pin["branches"]["adult_frontal_pa_unverified"]["bins"],
            "positive score distribution mismatch")
    positive_groups = {CXR.fullmatch(item["image"])[1] for item in positive}
    require(len(positive_groups) == 44 and not positive_groups.intersection(item["group"] for item in roster),
            "source patient groups overlap")

    image_dir = WORK / "images"
    image_dir.mkdir(exist_ok=True)
    require({p.name for p in image_dir.glob("*.png")} <= {row["image"] for row in roster}, "unexpected cached PNG")

    def download(row):
        name = row["image"]
        raw = fetch("CXR_png/" + name, image_dir / name, 24_000_000, online)
        return digest(raw) if raw is not None else None

    with ThreadPoolExecutor(max_workers=8) as workers:
        digests = list(workers.map(download, roster))
    torch.set_num_threads(3)
    outcomes = []
    for row, image_sha in zip(roster, digests, strict=True):
        result = {**row, "png_sha256": image_sha}
        if image_sha is None:
            result["status"] = "png_unavailable"
        else:
            path = image_dir / row["image"]
            try:
                with Image.open(path) as img:
                    if img.format != "PNG":
                        raise ValueError("not PNG")
                    img.verify()
                with Image.open(path) as img:
                    img.load()
            except (OSError, ValueError, Image.DecompressionBombError):
                result["status"] = "png_decode_failed"
            else:
                prediction = run_cv(manifest, weights, path, MANIFEST_SHA, WEIGHTS_SHA, image_sha)
                result.update(status="scored", score=prediction["scores"][2])
        outcomes.append(result)
    save("control-results-private.json", outcomes)
    groups = {}
    for state in ("adult_pa", "adult_frontal_pa_unverified"):
        selected = [r for r in outcomes if r["state"] == state]
        groups[state] = {**score_summary([r["score"] for r in selected if "score" in r]),
                         "selected": len(selected), "status": dict(Counter(r["status"] for r in selected))}
    comparable = [r["score"] for r in outcomes if r["state"] == "adult_frontal_pa_unverified" and "score" in r]
    return {
        "units": "one image per Shenzhen source group",
        "marked_positive_adult_frontal_pa_unverified": score_summary(positives),
        "source_normal_control_by_view": groups,
        "scored_source_group_overlap": 0, "positive_above_normal_tie_half": bootstrap(positives, comparable),
        "control_png_inventory_sha256": digest(canonical([[r["image"], r["png_sha256"]] for r in outcomes])),
        "positive_input_inventory_sha256": pin["combined_input_inventory_sha256"],
        "positive_score_cache_sha256": POSITIVE_SCORE_CACHE_SHA,
        "holdout_sha256": HOLDOUT_SHA, "official_statistics_sha256": STATS_SHA,
        "model_manifest_sha256": MANIFEST_SHA, "model_weights_sha256": WEIGHTS_SHA, "cv_worker_sha256": worker_sha,
        "model": pin["model"], "preprocessing": pin["preprocessing"],
        "formal_development_and_test": [0, 0],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--screen-only", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    WORK.mkdir(exist_ok=True)
    rows, old, roster, results = screen(args.download)
    if not args.screen_only:
        results.update(run_comparison(rows, old, roster, args.download))
    print(json.dumps(results, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
