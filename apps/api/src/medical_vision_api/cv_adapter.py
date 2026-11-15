"""Explicit local, isolated CPU adapter; never reads external-service configuration."""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .image_routes import private_file
from .run_contract import evidence_items

SAMPLE_1_SHA = "b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3"
WORKER = Path(__file__).resolve().parents[4] / "scripts/probes/v03/cv_worker.py"


class CVUnavailable(Exception):
    pass


def run_cv(row: dict[str, Any]) -> dict[str, Any]:
    if row["source_kind"] != "sample" or row["input_sha256"] != SAMPLE_1_SHA:
        raise CVUnavailable("input_not_approved")
    executable = os.environ.get("VISION_V03_CV_PYTHON", "")
    manifest = os.environ.get("VISION_V03_CV_MANIFEST", "")
    weights = os.environ.get("VISION_V03_CV_WEIGHTS", "")
    if not all((executable, manifest, weights)) or not all(
        Path(x).is_absolute() for x in (executable, manifest, weights)
    ):
        raise CVUnavailable("not_configured")
    try:
        result = subprocess.run(
            [
                executable,
                "-I",
                str(WORKER),
                "--manifest",
                manifest,
                "--weights",
                weights,
                "--image",
                str(private_file(row["storage_key"])),
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
            env={"PATH": "/usr/bin:/bin", "PYTHONNOUSERSITE": "1"},
        )
        output = json.loads(result.stdout)
        if (
            output.get("model") != "v0.15-five-label-cnn-v2"
            or output.get("preprocessing") != "grayscale-bilinear-224-div255-v1"
        ):
            raise ValueError("unexpected worker metadata")
        evidence_items(output["scores"])
        return {
            "scores": output["scores"],
            "model": output["model"],
            "preprocessing": output["preprocessing"],
        }
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        raise CVUnavailable("worker_failed") from exc
