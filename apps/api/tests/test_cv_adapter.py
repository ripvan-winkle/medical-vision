import pytest

from medical_vision_api.cv_adapter import CVUnavailable, run_cv


def test_cv_refuses_unconfigured_and_nonapproved_input(monkeypatch):
    for key in (
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(CVUnavailable):
        run_cv(
            {"source_kind": "sample", "input_sha256": "wrong", "storage_key": "a" * 32}
        )
    with pytest.raises(CVUnavailable):
        run_cv(
            {
                "source_kind": "upload",
                "input_sha256": "b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3",
                "storage_key": "a" * 32,
            }
        )
