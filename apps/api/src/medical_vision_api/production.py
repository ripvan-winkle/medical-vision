"""Explicit production factory. External calls remain disabled by default."""

import os
import re
from pathlib import Path

from .config import Settings
from .explainer import ExplainerConfig, validate_url
from .invited_learning import PRODUCTION_CONFIG_KEY, load_invitation
from .main import create_app
from .production_assets import validate_assets
from .production_capacity import capacity
from .production_permits import PersistentExternalPermit
from .research import ExplanationService


def create_production_app():
    if (
        os.environ.get("VISION_TRUSTED_ORIGIN") != "https://vision.winklelabs.com"
        or os.environ.get("VISION_LOCAL_HTTP") != "0"
    ):
        raise ValueError(
            "Production requires its explicit HTTPS origin and secure cookie mode"
        )
    if os.environ.get("VISION_DATABASE_URL") or not os.environ.get(
        "VISION_DATABASE_PASSWORD_FILE"
    ):
        raise ValueError("Production database must use a password secret file")
    if any(
        os.environ.get(key)
        for key in (
            "VISION_V03_TEST_IMAGE_HASHES",
            "VISION_V03_TEST_FAIL_STAGE",
            "VISION_V03_INTEGRATION_URL",
        )
    ):
        raise ValueError("Test and integration transports are forbidden in production")
    if capacity() is None:
        raise ValueError("Production requires a bounded VISION_RUN_CAPACITY")
    for key in (
        "VISION_IMAGE_ROOT",
        "VISION_SAMPLE_MANIFEST",
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
        "VISION_CV_WORKER",
    ):
        if not os.environ.get(key) or not Path(os.environ[key]).is_absolute():
            raise ValueError(f"Production requires an absolute {key}")
    image_root = Path(os.environ["VISION_IMAGE_ROOT"])
    executable = Path(os.environ["VISION_V03_CV_PYTHON"])
    worker = Path(os.environ["VISION_CV_WORKER"])
    if not image_root.is_dir() or not os.access(image_root, os.W_OK):
        raise ValueError("Production image storage is unavailable")
    if (
        not executable.is_file()
        or not os.access(executable, os.X_OK)
        or not worker.is_file()
    ):
        raise ValueError("Production CPU worker is unavailable")
    validate_assets()
    mode = os.environ.get("VISION_EXPLANATION_ENABLED", "0")
    if mode not in ("0", "1"):
        raise ValueError("Invalid explanation mode")
    followup_path = os.environ.get(PRODUCTION_CONFIG_KEY)
    generation = load_invitation(Path(followup_path), production=True) if followup_path else None
    app = create_app(Settings.from_env(), generation_services=generation)
    knowledge_submission = os.environ.get("VISION_KNOWLEDGE_SUBMISSION_ENABLED", "1")
    if knowledge_submission not in {"0", "1"}:
        raise ValueError("Invalid knowledge submission configuration")
    app.state.knowledge_submission_enabled = knowledge_submission == "1"
    app.state.knowledge_followup_required = True
    if mode == "1":
        base = os.environ.get("VISION_EXPLAINER_BASE_URL", "")
        model = os.environ.get("VISION_EXPLAINER_MODEL", "")
        key_file = os.environ.get("VISION_EXPLAINER_API_KEY_FILE", "")
        if (
            not key_file
            or not Path(key_file).is_absolute()
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", model)
        ):
            raise ValueError("Invalid explanation configuration")
        validate_url(base)
        try:
            key = Path(key_file).read_text().strip()
        except OSError as exc:
            raise ValueError("Explanation secret unavailable") from exc
        if not key:
            raise ValueError("Explanation secret unavailable")
        app.state.explanation_service = ExplanationService(
            ExplainerConfig(base, model, key),
            authorized=True,
            permit=PersistentExternalPermit(lambda: app.state.engine),
        )
    return app
