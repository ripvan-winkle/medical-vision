"""Check approved, mounted metadata before production starts; never read weights."""

import hashlib
import json
import os
from pathlib import Path

from .cv_contract import MANIFEST_SHA256
from .sample_provenance import REGISTERED_SAMPLE_HASHES


def validate_assets() -> None:
    manifest = Path(os.environ["VISION_V03_CV_MANIFEST"])
    weights = Path(os.environ["VISION_V03_CV_WEIGHTS"])
    if (
        not manifest.is_file()
        or manifest.resolve() != manifest
        or manifest.stat().st_size > 65536
    ):
        raise ValueError("Invalid model manifest")
    if (
        not weights.is_file()
        or weights.resolve() != weights
        or os.path.samestat(manifest.stat(), weights.stat())
    ):
        raise ValueError("Invalid model weights path")
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Unrecognized model manifest")
    sample_manifest = Path(os.environ["VISION_SAMPLE_MANIFEST"])
    try:
        if sample_manifest.stat().st_size > 65536:
            raise ValueError("Invalid sample manifest")
        data = json.loads(sample_manifest.read_text())
        if (
            not isinstance(data, list)
            or len(data) != 5
            or {row.get("id") for row in data} != set(REGISTERED_SAMPLE_HASHES)
        ):
            raise ValueError("Invalid sample manifest")
        for row in data:
            name = row.get("path")
            if (
                not isinstance(name, str)
                or Path(name).name != name
                or name in ("", ".", "..")
                or row.get("approved") is not True
            ):
                raise ValueError("Invalid sample entry")
            path = sample_manifest.parent / name
            if not path.is_file() or path.resolve() != path:
                raise ValueError("Invalid sample path")
            expected_input, expected_saved = REGISTERED_SAMPLE_HASHES[row["id"]]
            if (
                row.get("input_sha256") != expected_input
                or row.get("sha256") != expected_saved
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected_saved
            ):
                raise ValueError("Unrecognized sample")
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid sample manifest") from exc
