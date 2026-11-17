"""Public identifiers and safe, metadata-only local CV configuration summary."""

import hashlib
import os
import stat
from pathlib import Path

MODEL_VERSION = "v0.15-five-label-cnn-v2"
PREPROCESSING_VERSION = "grayscale-bilinear-224-div255-v1"
MANIFEST_SHA256 = "977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd"
MAX_MANIFEST_BYTES = 64 * 1024
CONFIG_KEYS = (
    "VISION_V03_CV_PYTHON",
    "VISION_V03_CV_MANIFEST",
    "VISION_V03_CV_WEIGHTS",
)


def configuration_summary() -> dict:
    values = [os.environ.get(key, "") for key in CONFIG_KEYS]
    # Preserve the existing field's meaning for older clients: file presence only.
    try:
        configured = all(
            value and Path(value).is_absolute() and Path(value).is_file()
            for value in values
        )
    except (OSError, ValueError):
        configured = False
    result = {
        "cv_configured": bool(configured),
        "cv_status": "missing",
        "cv_model_version": None,
        "cv_preprocessing_version": None,
    }
    if not all(values):
        return result
    result["cv_status"] = "invalid"
    try:
        executable, manifest, weights = (Path(value) for value in values)
        if (
            not configured
            or not os.access(executable, os.X_OK)
            or manifest.resolve(strict=True) != manifest
            or weights.resolve(strict=True) != weights
        ):
            return result
        weight_stat = weights.stat()  # Metadata only: never open or hash weights.
        if os.path.samestat(manifest.stat(), weight_stat):
            return result
        flags = (
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        )
        fd = os.open(manifest, flags)
        try:
            manifest_stat = os.fstat(fd)
            if (
                not stat.S_ISREG(manifest_stat.st_mode)
                or manifest_stat.st_size > MAX_MANIFEST_BYTES
                or os.path.samestat(manifest_stat, weight_stat)
            ):
                return result
            with os.fdopen(fd, "rb", closefd=False) as file:
                data = file.read(MAX_MANIFEST_BYTES + 1)
        finally:
            os.close(fd)
        if (
            len(data) > MAX_MANIFEST_BYTES
            or hashlib.sha256(data).hexdigest() != MANIFEST_SHA256
        ):
            return result
    except (OSError, ValueError):
        return result
    result.update(
        cv_status="candidate",
        cv_model_version=MODEL_VERSION,
        cv_preprocessing_version=PREPROCESSING_VERSION,
    )
    return result
