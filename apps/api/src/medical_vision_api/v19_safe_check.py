"""Local typed fact projection for two exhausted trials, never a model answer."""

import math

from .v19_grounded_contract import CASES, VERSION, build_body
from .v19_quality_registration import payload_digest


def project(row):
    if (
        row.get("status") not in ("failed", "rejected")
        or row.get("contract_version") != VERSION
    ):
        return None
    try:
        snapshot = row["source_snapshot"]
        registration = snapshot["schema_repair"]
        case = registration["case"]
        payload = snapshot["payload"]
        if (
            case not in ("V19-N02", "V19-N03")
            or registration["purpose"] != "targeted_schema_repair_once"
            or registration["owner_id"] != str(row["owner_id"])
            or registration["run_id"] != str(row["run_id"])
            or registration["body_key"] != row["body_key"]
            or row["question"] != CASES[case]["question"]
            or payload["question"] != row["question"]
            or payload.get("knowledge") != []
            or "output_constraints" not in payload
            or registration["payload_digest"] != payload_digest(payload)
            or registration["request_digest"] != row["request_digest"]
        ):
            return None
        build_body(payload)  # strict canonical source validation, no network
        evidence = []
        for item in payload["evidence"]:
            value = item["score"]
            if value is not None and (
                type(value) not in (int, float) or not math.isfinite(value)
            ):
                return None
            evidence.append(
                {
                    key: item[key]
                    for key in (
                        "reference",
                        "label",
                        "score",
                        "model_version",
                        "limitation",
                    )
                }
            )
        source = payload["sample_source"]
        return {
            "kind": "local_frozen_fact_check",
            "sources": {
                "evidence": evidence,
                "sample_source": {
                    "reference": "S1",
                    "labels": [
                        {key: label[key] for key in ("name", "meaning")}
                        for label in source["labels"]
                    ],
                    "limitation": source["limitation"],
                },
                "knowledge": [],
            },
        }
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def derive_explicit_source_links(
    answer_text,
    model_refs,
    snapshot,
    *,
    record_scope,
    requested_scope,
    snapshot_digest,
):
    """Derive local links, not model citations or semantic/publication approval.

    `snapshot` is the complete frozen source_snapshot containing `payload`.
    `snapshot_digest` must be its trusted stored canonical SHA256, not a digest
    supplied by an untrusted answer. Scope dictionaries have exactly owner_id,
    run_id and body_key as nonempty strings. This pure function never changes
    the answer, model_refs, record status, snapshot, or ordinary GET behavior.
    """
    import copy
    import re

    from .v19_grounded_contract import digest

    keys = {"owner_id", "run_id", "body_key"}
    for scope in (record_scope, requested_scope):
        if (
            not isinstance(scope, dict)
            or set(scope) != keys
            or any(not isinstance(v, str) or not v for v in scope.values())
        ):
            raise ValueError("source_scope_invalid")
    if record_scope != requested_scope:
        raise ValueError("source_scope_mismatch")
    if (
        not isinstance(snapshot_digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", snapshot_digest)
        or not isinstance(snapshot, dict)
        or digest(snapshot) != snapshot_digest
    ):
        raise ValueError("source_snapshot_mismatch")
    if (
        not isinstance(answer_text, str)
        or len(answer_text) > 4000
        or not isinstance(model_refs, list)
        or any(not isinstance(ref, str) for ref in model_refs)
    ):
        raise ValueError("safe_answer_shape_invalid")
    try:
        payload = snapshot["payload"]
        build_body(payload)  # exact frozen sent-source contract; no side effects
        table = {item["reference"]: "evidence" for item in payload["evidence"]}
        table[payload["sample_source"]["reference"]] = "sample_source"
        table.update({item["reference"]: "knowledge" for item in payload["knowledge"]})
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError("sent_source_table_invalid") from exc
    links = []
    seen = set(model_refs)
    # Literal explicit IDs only. Do not link S1 inside S10, ASCII identifiers,
    # URLs or filenames. No implicit inference from clinical terms or numbers.
    for match in re.finditer(
        r"(?<![A-Za-z0-9_./:-])[ESK][0-9]+(?![A-Za-z0-9_./:-])", answer_text
    ):
        ref = match.group()
        if ref in table and ref not in seen:
            links.append(
                {
                    "reference": ref,
                    "source_kind": table[ref],
                    "origin": "application-derived",
                }
            )
            seen.add(ref)
    return {
        "kind": "application-derived-explicit-source-links",
        "model_refs": copy.deepcopy(model_refs),
        "derived_links": links,
        "record_scope": copy.deepcopy(record_scope),
        "snapshot_digest": snapshot_digest,
    }


def reviewed_history_replay(
    frozen_input,
    binding,
    qa_report_bytes,
    *,
    requested_scope,
    attempt_id,
    record_status,
):
    """QA-only projection of explicitly reviewed saved text; never publication.

    Caller supplies a locally protected review binding and the real authenticated
    GET scope. Any mismatch fails closed. No status, prior, or database mutation.
    """
    import copy
    import hashlib

    from .v19_grounded_contract import digest

    try:
        if (
            set(binding)
            != {
                "kind",
                "attempt_id",
                "scope",
                "input_digest",
                "snapshot_digest",
                "response_digest",
                "envelope_digest",
                "qa_report_digest",
                "conclusion",
            }
            or binding["kind"] != "qa-reviewed-history-binding-v1"
            or binding["conclusion"] != "material_semantic_pass_offline_only"
            or record_status != "failed"
            or frozen_input["status"] != "failed"
            or str(attempt_id) != binding["attempt_id"]
            or frozen_input["attempt_id"] != binding["attempt_id"]
            or requested_scope != binding["scope"]
            or frozen_input["scope"] != binding["scope"]
            or digest(frozen_input) != binding["input_digest"]
            or frozen_input["snapshot_digest"] != binding["snapshot_digest"]
            or hashlib.sha256(qa_report_bytes).hexdigest()
            != binding["qa_report_digest"]
        ):
            return None
        diagnostic = frozen_input["diagnostic"]
        response = diagnostic["response"]
        if (
            set(response) != {"answer", "references", "next_step"}
            or digest(response) != binding["response_digest"]
            or diagnostic["envelope_sha256"] != binding["envelope_digest"]
        ):
            return None
        # Bind the document to the actual saved object, not merely any PASS file.
        report = qa_report_bytes.decode("utf-8")
        if (
            any(
                value not in report
                for value in (
                    binding["attempt_id"],
                    binding["response_digest"],
                    binding["envelope_digest"],
                )
            )
            or "Independent material-semantic conclusion: PASS" not in report
        ):
            return None
        snapshot = frozen_input["source_snapshot"]
        links = derive_explicit_source_links(
            response["answer"],
            response["references"],
            snapshot,
            record_scope=frozen_input["scope"],
            requested_scope=requested_scope,
            snapshot_digest=binding["snapshot_digest"],
        )
        payload = snapshot["payload"]
        table = {item["reference"]: "open_evidence" for item in payload["evidence"]}
        table["S1"] = "open_sample_labels"
        table.update(
            {item["reference"]: "open_knowledge" for item in payload["knowledge"]}
        )
        step = response["next_step"]
        if (
            not isinstance(step, dict)
            or set(step) != {"action", "reference"}
            or step.get("reference") not in response["references"]
            or table.get(step.get("reference")) != step.get("action")
        ):
            return None
        if any(ref not in table for ref in response["references"]):
            return None
        return {
            "kind": "independently_reviewed_history_replay",
            "answer": {
                "text": response["answer"],
                "references": copy.deepcopy(response["references"]),
                "next_step": copy.deepcopy(step),
            },
            "sources": copy.deepcopy(
                {
                    "evidence": payload["evidence"],
                    "sample_source": payload["sample_source"],
                    "knowledge": payload["knowledge"],
                    "sample_details": snapshot.get("sample", {}),
                    "knowledge_sources": snapshot.get("knowledge_sources", []),
                }
            ),
            "model_refs": links["model_refs"],
            "derived_links": links["derived_links"],
            "snapshot_digest": binding["snapshot_digest"],
            "review_status": "offline_material_semantic_pass_not_online_approval",
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
