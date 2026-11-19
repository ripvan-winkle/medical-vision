"""Ordinary local assembly for confirmed uploads and approved samples."""

import os

from . import research
from .cv_adapter import CVUnavailable
from .main import create_app
from .research_generation import GenerationServices
from .sample_provenance import REGISTERED_SAMPLE_HASHES
from .v27_batch import configured_batch


def create_ordinary_app(*, generation_services: GenerationServices | None = None):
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
    allow_local_uploads = os.environ.get("VISION_LOCAL_HTTP") == "1"
    original = research.run_cv

    def approved_cv(row):
        # execute_run only supplies an owner's confirmed input. The worker
        # verifies the server-side saved image and model digests for either path.
        source = row.get("source_kind")
        if (source == "sample" and row.get("input_sha256") in approved
                or source == "upload" and allow_local_uploads):
            return original(row)
        raise CVUnavailable("input_not_approved")

    research.run_cv = approved_cv
    app = create_app() if generation_services is None else create_app(generation_services=generation_services)
    if batch_id := configured_batch():
        app.state.v27_batch_id = batch_id
    return app
