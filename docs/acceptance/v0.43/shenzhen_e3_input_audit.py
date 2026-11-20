"""Audit the frozen Shenzhen comparison without changing its inputs or scores."""

import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import torch
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/probes/v03"))
from cv_worker import ENGLISH_LABELS, MANIFEST_SHA, WEIGHTS_SHA, run_cv


def read_group(folder, filename, group):
    root = ROOT / "storage" / folder
    rows = json.loads((root / filename).read_text())
    return [(root / "images" / row["image"], row, group) for row in rows if "score" in row]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def band(score):
    if score < 0.2:
        return "low"
    return "middle" if score < 0.5 else "high"


def audit():
    marked = read_group("v43-shenzhen", "private-results.json", "marked")
    normal = read_group("v43-shenzhen-control", "control-results-private.json", "normal")
    model = ROOT.parent / "medical-imaging-data/runs/v015-final-20261012-001-output"
    worker = ROOT / "scripts/probes/v03/cv_worker.py"
    torch.set_num_threads(3)
    if (len(marked), len(normal)) != (44, 88):
        raise ValueError("frozen strata changed")

    groups = defaultdict(list)
    raw_digests = set()
    prepared_digests = set()
    max_difference = 0.0
    for path, recorded, group in marked + normal:
        raw_sha = digest(path.read_bytes())
        if raw_sha != recorded["png_sha256"]:
            raise ValueError("frozen PNG changed")
        raw_digests.add(raw_sha)
        with Image.open(path) as image:
            if image.format != "PNG":
                raise ValueError("unexpected image format")
            mode = image.mode
            prepared = ImageOps.exif_transpose(image).convert("L").resize((224, 224), Image.Resampling.BILINEAR)
            prepared_digests.add(digest(prepared.tobytes()))
            histogram = prepared.histogram()
        result = run_cv(model / "final.manifest.json", model / "final.weights.pt",
                        path, MANIFEST_SHA, WEIGHTS_SHA, raw_sha)
        score = result["scores"][ENGLISH_LABELS.index("Effusion")]
        difference = abs(score - recorded["score"])
        if difference > 1e-7 or band(score) != band(recorded["score"]):
            raise ValueError("frozen E3 replay mismatch")
        max_difference = max(difference, max_difference)
        groups[f"{group}_{band(score)}"].append({
            "mode": mode,
            "distinct_levels": sum(count > 0 for count in histogram),
            "black_share": histogram[0] / (224 * 224),
            "white_share": histogram[255] / (224 * 224),
        })

    by_stratum = {}
    for key, rows in sorted(groups.items()):
        levels = [item["distinct_levels"] for item in rows]
        by_stratum[key] = {
            "n": len(rows),
            "png_modes": dict(Counter(item["mode"] for item in rows)),
            "min_distinct_gray_levels": min(levels),
            "median_black_fraction": statistics.median(item["black_share"] for item in rows),
            "median_white_fraction": statistics.median(item["white_share"] for item in rows),
        }
    return {
        "unique_raw_png": len(raw_digests),
        "unique_preprocessed_224px": len(prepared_digests),
        "max_abs_e3_replay_difference": max_difference,
        "model_manifest_sha256": MANIFEST_SHA,
        "model_weights_sha256": WEIGHTS_SHA,
        "cv_worker_sha256": digest(worker.read_bytes()),
        "formal_patients": {"development": 0, "sealed_test": 0},
        "strata": by_stratum,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
