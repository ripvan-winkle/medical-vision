"""Run with the Vision CV interpreter; write anonymous weak labels and logits locally."""
import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import torch
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/probes/v03"))
sys.path.insert(0, str(ROOT / "docs/acceptance/v0.37"))
from cv_worker import ENGLISH_LABELS, MANIFEST_SHA, WEIGHTS_SHA, Model, read_pinned
from recount_nih import DEMO_ENTRIES, adult_frontal, first_per_patient, sha

SALT = "vision-20261120-weak-exploration/"
LIMIT = 1500


def main(data, output):
    torch.set_num_threads(3)
    raw = data / "raw/nih-cxr14"
    model_dir = data / "runs/v015-final-20261012-001-output"
    profile = data / "runs/v015-group-profile-20261012-single"
    pinned = json.loads((ROOT / "docs/acceptance/v0.37/nih-inventory.json").read_text())["sha256"]
    meta = raw / "Data_Entry_2017_v2020.csv"
    train = profile / "train-dev/train-dev-manifest.json"
    holdout = profile / "holdout-sealed/holdout-manifest.json"
    for path, key in [(meta, "source_metadata"), (train, "train_dev_manifest"), (holdout, "holdout_manifest")]:
        assert sha(path) == pinned[key]
    with meta.open(encoding="utf-8-sig", newline="") as f:
        rows = {r["Image Index"]: r for r in csv.DictReader(f)}
    used = json.loads(train.read_bytes())
    history = used["train"] + used["dev"] + json.loads(holdout.read_bytes())["rows"]
    excluded = {rows[Path(r["image"]).name]["Patient ID"] for r in history}
    excluded.update(rows[n]["Patient ID"] for n in DEMO_ENTRIES)
    images = raw / "images"
    present = {f.name for f in images.iterdir() if f.is_file()}
    names = first_per_patient((n for n, r in rows.items() if n in present and r["Patient ID"] not in excluded
                               and adult_frontal(r) and r["View Position"] == "PA"), rows)
    assert len(names) == 4937
    names.sort(key=lambda n: hashlib.sha256((SALT + rows[n]["Patient ID"]).encode()).digest())
    names = names[:LIMIT]
    assert len({rows[n]["Patient ID"] for n in names}) == LIMIT
    manifest = json.loads(read_pinned(model_dir / "final.manifest.json", MANIFEST_SHA))
    assert manifest["labels"] == ENGLISH_LABELS and manifest["weights_sha256"] == WEIGHTS_SHA
    checkpoint = torch.load(io.BytesIO(read_pinned(model_dir / "final.weights.pt", WEIGHTS_SHA)), weights_only=True, map_location="cpu")
    model = Model().cpu().eval()
    model.load_state_dict(checkpoint["state_dict"], strict=True)
    results = []
    with torch.inference_mode():
        for start in range(0, len(names), 12):
            batch = names[start:start + 12]
            tensors = []
            for n in batch:
                with Image.open(images / n) as im:
                    pixels = ImageOps.exif_transpose(im).convert("L").resize((224, 224), Image.Resampling.BILINEAR)
                    tensors.append(torch.frombuffer(bytearray(pixels.tobytes()), dtype=torch.uint8).reshape(1, 224, 224))
            logits = model(torch.stack(tensors).float() / 255.0)
            assert torch.isfinite(logits).all()
            for n, scores in zip(batch, logits.tolist(), strict=True):
                labels = rows[n]["Finding Labels"].split("|")
                results.append({"logit": scores, "listed": [int(label in labels) for label in ENGLISH_LABELS]})
    output.write_text(json.dumps(results))
    print(f"{len(results)} single-patient images scored; {4937-len(results)} reserved outside this probe.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.data.resolve(), args.output)
