"""Ordinary local assembly: approved sample CV and deterministic explanations."""

import os

from . import research
from .cv_adapter import CVUnavailable
from .main import create_app
from .sample_provenance import REGISTERED_SAMPLE_HASHES


def create_ordinary_app():
    if any(
        os.environ.get(key)
        for key in (
            "VISION_V03_TEST_IMAGE_HASHES",
            "VISION_V03_TEST_FAIL_STAGE",
            "VISION_V03_INTEGRATION_URL",
            "VISION_REVIEW_REAL",
        )
    ):
        raise ValueError("Ordinary mode rejects acceptance and test configuration")
    approved = {pair[1] for pair in REGISTERED_SAMPLE_HASHES.values()}
    original = research.run_cv

    def approved_cv(row):
        if (
            row.get("source_kind") != "sample"
            or row.get("input_sha256") not in approved
        ):
            raise CVUnavailable("not_authorized_sample")
        return original(row)

    research.run_cv = approved_cv
    return create_app()
