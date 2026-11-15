import json
from types import SimpleNamespace

import pytest

from medical_vision_api import cv_adapter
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
    "source_kind,digest",
    [("sample", f"{i:064x}") for i in range(1, 6)]
    + [("upload", f"{i:064x}") for i in (6, 7)],
)
def test_cv_passes_only_confirmed_saved_hash_to_worker(
    monkeypatch, tmp_path, source_kind, digest
):
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    for key in (
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
    ):
        monkeypatch.setenv(key, "/absolute/fixture")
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
    assert args[args.index("--image") + 1] == str(tmp_path / ("a" * 32 + ".png"))
    assert options["timeout"] == 120
    assert result["scores"] == [0.1] * 5
