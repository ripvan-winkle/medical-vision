"""Explicit local, isolated CPU adapter; never reads external-service configuration."""

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from .cv_contract import MODEL_VERSION, PREPROCESSING_VERSION
from .image_routes import private_file, verified_private_image
from .images import UnsupportedImageDepth, require_research_bit_depth
from .run_contract import evidence_items

SAMPLE_1_SHA = "b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3"
WORKER = (
    Path(os.environ["VISION_CV_WORKER"])
    if os.environ.get("VISION_CV_WORKER")
    else Path(__file__).resolve().parents[4] / "scripts/probes/v03/cv_worker.py"
)


class CVUnavailable(Exception):
    pass


def run_cv(row: dict[str, Any]) -> dict[str, Any]:
    # The caller loads these values from the owner's confirmed database record.
    # Never accept a path or digest supplied by the HTTP request.
    if row["source_kind"] not in ("sample", "upload") or not re.fullmatch(
        r"[0-9a-f]{64}", row.get("saved_sha256", "")
    ):
        raise CVUnavailable("input_not_approved")
    executable = os.environ.get("VISION_V03_CV_PYTHON", "")
    manifest = os.environ.get("VISION_V03_CV_MANIFEST", "")
    weights = os.environ.get("VISION_V03_CV_WEIGHTS", "")
    if not all((executable, manifest, weights)) or not all(
        Path(x).is_absolute() for x in (executable, manifest, weights)
    ):
        raise CVUnavailable("not_configured")
    try:
        image = private_file(row["storage_key"])
        require_research_bit_depth(verified_private_image(image, row["saved_sha256"]))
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
                str(image),
                "--image-sha256",
                row["saved_sha256"],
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
            output.get("model") != MODEL_VERSION
            or output.get("preprocessing") != PREPROCESSING_VERSION
        ):
            raise ValueError("unexpected worker metadata")
        evidence_items(output["scores"])
        return {
            "scores": output["scores"],
            "model": output["model"],
            "preprocessing": output["preprocessing"],
        }
    except UnsupportedImageDepth as exc:
        raise CVUnavailable("unsupported_bit_depth") from exc
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
        raise CVUnavailable("worker_failed") from exc
