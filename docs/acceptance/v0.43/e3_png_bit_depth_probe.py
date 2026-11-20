"""Exercise the frozen Vision worker on equivalent 8-bit and 16-bit synthetic PNGs."""

import hashlib
import json
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from e3_external_png import convert_png
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/probes/v03"))
from cv_worker import ENGLISH_LABELS, MANIFEST_SHA, WEIGHTS_SHA, run_cv


def main():
    model_dir = ROOT.parent / "medical-imaging-data/runs/v015-final-20261012-001-output"
    torch.set_num_threads(3)
    size = (192, 224)
    ramp = bytes(range(32, 224)) * size[1]
    wide = struct.pack(f"<{len(ramp)}H", *(value * 257 for value in ramp))
    inputs = {
        "raw_16bit": Image.frombytes("I;16", size, wide),
        "equivalent_8bit": Image.frombytes("L", size, ramp),
    }
    summaries = {}
    with TemporaryDirectory(prefix="vision-e3-bit-depth-") as folder:
        folder = Path(folder).resolve()
        for name, image in inputs.items():
            image.save(folder / f"{name}.png")
        source = (folder / "raw_16bit.png").read_bytes()
        converted = convert_png(source, black=0, white=65535)
        (folder / "converted_16bit.png").write_bytes(converted)
        scores = {}
        for name in (*inputs, "converted_16bit"):
            path = folder / f"{name}.png"
            raw = path.read_bytes()
            with Image.open(path) as decoded:
                mode = decoded.mode
                prepared = ImageOps.exif_transpose(decoded).convert("L").resize(
                    (224, 224), Image.Resampling.BILINEAR,
                )
            result = run_cv(model_dir / "final.manifest.json", model_dir / "final.weights.pt",
                            path, MANIFEST_SHA, WEIGHTS_SHA, hashlib.sha256(raw).hexdigest())
            scores[name] = result["scores"]
            histogram = prepared.histogram()
            summaries[name] = {
                "png_bit_depth": raw[24],
                "pil_mode": mode,
                "prepared_gray_levels": sum(bool(count) for count in histogram),
                "prepared_white_fraction": histogram[255] / (224 * 224),
                "prepared_pixels_sha256": hashlib.sha256(prepared.tobytes()).hexdigest(),
                "synthetic_e3": result["scores"][ENGLISH_LABELS.index("Effusion")],
            }
    if summaries["converted_16bit"] != summaries["equivalent_8bit"] or (
        scores["converted_16bit"] != scores["equivalent_8bit"]
    ):
        raise ValueError("converted synthetic input differs from the equivalent 8-bit control")
    summaries["matches_all_five_scores"] = True
    print(json.dumps(summaries, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
