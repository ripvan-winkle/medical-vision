import hashlib
import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from medical_vision_api import cv_adapter, research
from medical_vision_api.cv_adapter import CVUnavailable, run_cv


def test_cv_refuses_unconfigured_and_invalid_record(monkeypatch):
    for key in (
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(CVUnavailable, match="not_configured"):
        run_cv(
            {"source_kind": "sample", "saved_sha256": "a" * 64, "storage_key": "a" * 32}
        )
    for row in (
        {"source_kind": "other", "saved_sha256": "a" * 64},
        {"source_kind": "upload", "saved_sha256": "not-a-hash"},
        {"source_kind": "sample"},
    ):
        with pytest.raises(CVUnavailable, match="input_not_approved"):
            run_cv(row)


@pytest.mark.parametrize(
    "source_kind,value",
    [("sample", i) for i in range(1, 6)] + [("upload", i) for i in (6, 7)],
)
def test_cv_passes_only_confirmed_saved_hash_to_worker(
    monkeypatch, tmp_path, source_kind, value
):
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    for key in (
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
    ):
        monkeypatch.setenv(key, "/absolute/fixture")
    path = tmp_path / ("a" * 32 + ".png")
    Image.new("L", (2, 2), value).save(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    calls = []

    def invoke(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(
            stdout=json.dumps(
                {
                    "scores": [0.1] * 5,
                    "model": "v0.15-five-label-cnn-v2",
                    "preprocessing": "grayscale-bilinear-224-div255-v1",
                }
            )
        )

    monkeypatch.setattr(cv_adapter.subprocess, "run", invoke)
    row = {
        "source_kind": source_kind,
        "saved_sha256": digest,
        "input_sha256": "f" * 64,
        "storage_key": "a" * 32,
    }
    result = run_cv(row)
    args, options = calls[0]
    assert args[args.index("--image-sha256") + 1] == digest
    assert args[args.index("--image") + 1] == str(path)
    assert options["timeout"] == 120
    assert result["scores"] == [0.1] * 5

def test_legacy_cv_stage_checks_verified_depth_even_if_prepare_already_passed(monkeypatch, tmp_path):
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    for key in ("VISION_V03_CV_PYTHON", "VISION_V03_CV_MANIFEST", "VISION_V03_CV_WEIGHTS"):
        monkeypatch.setenv(key, "/absolute/fixture")
    storage_key = "a" * 32
    data = BytesIO()
    Image.new("I;16", (2, 2), 2048).save(data, format="PNG")
    (tmp_path / f"{storage_key}.png").write_bytes(data.getvalue())
    row = {
        "source_kind": "upload", "storage_key": storage_key,
        "saved_sha256": hashlib.sha256(data.getvalue()).hexdigest(),
    }

    def unexpected_worker(*args, **kwargs):
        pytest.fail("unsupported depth reached the CV worker")

    monkeypatch.setattr(cv_adapter.subprocess, "run", unexpected_worker)
    with pytest.raises(CVUnavailable, match="unsupported_bit_depth"):
        run_cv(row)
    with pytest.raises(research.StageFailure) as failure:
        research.run_stage("cv", row, {"prepare": {"synthetic": False}})
    assert failure.value.code == "unsupported_bit_depth"
