"""Synthetic request payloads for repository tests without private archives."""

from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.run_contract import evidence_items
from medical_vision_api.sample_learning import for_registered_sample
from medical_vision_api.sample_provenance import REGISTERED_SAMPLE_HASHES
from medical_vision_api.v19_grounded_contract import CASES, build_payload


def synthetic_payload(case: str, **options):
    sample_id = CASES[case]["sample_id"]
    sample = for_registered_sample(sample_id, *REGISTERED_SAMPLE_HASHES[sample_id])
    return build_payload(
        CASES[case]["question"],
        evidence_items([0.1, 0.2, 0.3, 0.4, 0.5]),
        sample,
        model_version=MODEL_VERSION,
        **options,
    )
