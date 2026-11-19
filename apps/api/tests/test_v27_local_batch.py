"""Exercise the ordinary factory, private batch, and review operator offline."""

import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_records_v17 import ORIGIN, context, key, login  # noqa: F401
from test_v19_grounded_service import ENDPOINT, FAKE_KEY, config_file, response_body

from medical_vision_api import grounded_followups, main, ordinary, research, v27_batch
from medical_vision_api import v19_grounded_service as service
from medical_vision_api.cv_contract import MODEL_VERSION
from medical_vision_api.v19_grounded_contract import (
    CASES,
    SOURCE_CLARIFICATIONS,
    VERSION,
)

ROOT = Path(__file__).resolve().parents[3]


def test_ordinary_batch_review_timeout_and_legacy_isolation(
    context,  # noqa: F811
    monkeypatch,
    tmp_path,
    capsys,
):
    _, accounts, _, engine = context
    monkeypatch.delenv("VISION_V03_TEST_IMAGE_HASHES")
    monkeypatch.setenv(
        "VISION_SAMPLE_MANIFEST", str(ROOT / "data/samples/approved/manifest.json")
    )
    monkeypatch.setattr(research, "run_cv", research.run_cv)
    original = research.run_stage

    def stage(name, row, prior, **kwargs):
        if name == "cv":
            return {
                "scores": [0.1, 0.2, 0.3, 0.55381729, 0.5],
                "model": MODEL_VERSION,
                "preprocessing": "offline-fixture",
            }
        return original(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", stage)
    monkeypatch.delenv("VISION_V27_ENABLE_BATCH", raising=False)
    monkeypatch.delenv("VISION_V19_ENABLE_REAL", raising=False)
    assert ordinary.create_ordinary_app().state.v27_batch_id is None

    batch = str(uuid.uuid4())
    manifest = tmp_path / "owner-permit-fixture.json"
    monkeypatch.setenv("VISION_V27_ENABLE_BATCH", "1")
    monkeypatch.setenv("VISION_V27_BATCH_ID", batch)
    monkeypatch.setenv("VISION_V27_BATCH_MANIFEST", str(manifest))
    config_file(tmp_path, monkeypatch)
    assert main.create_app().state.v27_batch_id is None
    app = ordinary.create_ordinary_app()
    assert app.state.v27_batch_id == batch and app.state.allow_v19_trials is False

    authorized_rows = {}
    offered = {}
    sent = []

    def write_permit():
        manifest.write_text(
            json.dumps(
                {
                    "contract": v27_batch.CONTRACT,
                    "batch_id": batch,
                    "requests": list(authorized_rows.values()),
                }
            )
        )
        manifest.chmod(0o600)

    def provider(request):
        assert (
            str(request.url) == ENDPOINT
            and request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
        )
        raw = json.loads(request.content)["messages"][-1]["content"]
        payload = json.loads(raw)
        case = next(
            case
            for case, spec in CASES.items()
            if spec["question"] == payload["question"]
        )
        binding = offered[case]["v27_batch"]
        assert request.content == service.encoded(offered[case]["payload"], v27=True)
        assert service.request_digest(payload, v27=True) == offered[case]["request_digest"]
        if case == "V19-N08":
            assert json.loads(request.content)["messages"][0]["content"].endswith(offered[case]["output_guidance"])
        else:
            assert "output_guidance" not in offered[case]
        assert payload.get("source_clarification") == SOURCE_CLARIFICATIONS.get(case)
        for private in (
            batch,
            binding["owner_id"],
            binding["run_id"],
            binding["body_key"],
            FAKE_KEY,
        ):
            assert private not in raw
        sent.append(case)
        if case == "V19-N03":
            raise httpx.ReadTimeout("offline timeout", request=request)
        result = response_body()
        if case == "V19-N04":
            result["choices"][0]["message"]["content"] = json.dumps(
                {
                    "answer": "请打开 S1 核对原数据集记录。",
                    "references": ["S1"],
                    "next_step": {"action": "open_sample_labels", "reference": "S1"},
                }
            )
        if case == "V19-N08":
            result["choices"][0]["message"]["content"] = json.dumps(
                {
                    "answer": "1. K1 说明肺不张是肺未能完全扩张。2. E1 为 0.1000，只是未校准模型响应，不能作为诊断。",
                    "references": ["E1", "K1"],
                    "next_step": {"action": "open_knowledge", "reference": "K1"},
                },
                ensure_ascii=False,
            )
        return httpx.Response(200, json=result)

    mock = httpx.MockTransport(provider)
    no_external = httpx.Client.send

    def send_with_test_transport(client, request, **kwargs):
        if client._transport is mock:
            return mock.handle_request(request)
        return no_external(client, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", send_with_test_transport)
    monkeypatch.setattr(
        grounded_followups,
        "send",
        lambda payload, **kwargs: service.send(payload, transport=mock, **kwargs),
    )

    with (
        TestClient(app, headers=ORIGIN) as owner,
        TestClient(app, headers=ORIGIN) as other,
    ):
        login(owner, accounts["a"])
        login(other, accounts["b"])

        def create_run(sample):
            staged = owner.post("/api/image-inputs", data={"sample_id": sample})
            assert staged.status_code == 200, staged.text
            confirmed = owner.post(
                f"/api/image-inputs/{staged.json()['id']}/confirm",
                json={"confirmed": True},
            )
            assert confirmed.status_code == 200, confirmed.text
            started = owner.post(f"/api/image-records/{confirmed.json()['id']}/run")
            assert started.status_code == 200, started.text
            run = started.json()["id"]
            root = f"/api/research-runs/{run}"
            body_key = owner.get(root + "/followups").json()["body_key"]
            return root, body_key

        one = create_run("sample-1")
        two = create_run("sample-2")

        def preview(scope, case, **overrides):
            root, body_key = scope
            return owner.post(
                root + "/grounded-followups/preview",
                json={
                    "base": "machine",
                    "body_key": body_key,
                    "question": CASES[case]["question"],
                    **overrides,
                },
            )

        def allow(scope, case):
            value = preview(scope, case).json()
            assert not value["authorized"] and not value["slot_used"]
            offered[case] = value
            authorized_rows[case] = {
                k: v for k, v in value["v27_batch"].items() if k != "batch_id"
            }
            write_permit()
            return {
                "base": "machine",
                "body_key": scope[1],
                "batch_id": batch,
                "question": CASES[case]["question"],
                "request_digest": value["request_digest"],
            }

        live = one[0] + "/grounded-followups"
        first_case, second_case = v27_batch.FIRST, v27_batch.SECOND
        body = allow(one, first_case)
        first_binding = authorized_rows[first_case]
        historic = uuid.uuid4()
        with engine.begin() as connection:
            connection.execute(
                text("""
                INSERT INTO vision_grounded_followups
                  (id,owner_id,run_id,body_key,operation_id,question,contract_version,request_digest,source_snapshot,status,provider_http,reviewed_at,review_note)
                VALUES (:id,:owner,:run,:body,:op,:question,:version,:digest,CAST(:snapshot AS jsonb),'approved',200,now(),'legacy fixture')
            """),
                {
                    "id": historic,
                    "owner": first_binding["owner_id"],
                    "run": first_binding["run_id"],
                    "body": one[1],
                    "op": uuid.uuid4(),
                    "question": body["question"],
                    "version": VERSION,
                    "digest": body["request_digest"],
                    "snapshot": json.dumps(
                        {"payload": {}, "sample": {}, "knowledge_sources": []}
                    ),
                },
            )

        def legacy_status(status):
            with engine.begin() as connection:
                return connection.execute(
                    text("""
                    UPDATE vision_grounded_followups AS t SET status=:status WHERE id=:id RETURNING to_jsonb(t)
                """),
                    {"status": status, "id": historic},
                ).scalar_one()

        for status in ("inflight", "unknown", "pending_review"):
            legacy_status(status)
            held = preview(one, first_case).json()
            assert (
                held["wire_held"] and not held["authorized"] and not held["slot_used"]
            )
            assert owner.post(live, json=body, headers=key()).status_code == 409
        legacy_before = legacy_status("approved")
        assert preview(one, second_case).status_code == 422
        assert preview(one, first_case, body_key="stale").status_code == 409
        assert preview(one, first_case, base="draft:other").status_code == 422
        assert preview(one, first_case, question="自由问题").status_code == 422
        assert preview(two, first_case).status_code == 422
        assert other.post(live, json=body, headers=key()).status_code == 404
        assert (
            owner.post(
                live, json={**body, "batch_id": str(uuid.uuid4())}, headers=key()
            ).status_code
            == 409
        )
        assert (
            owner.post(
                live, json=body, headers={**key(), "Origin": "http://localhost:15173"}
            ).status_code
            == 403
        )
        manifest.chmod(0o644)
        assert owner.post(live, json=body, headers=key()).status_code == 403
        authorized_rows[first_case] = {**first_binding, "payload_digest": "b" * 64}
        write_permit()
        assert owner.post(live, json=body, headers=key()).status_code == 403
        authorized_rows[first_case] = first_binding
        write_permit()
        assert preview(one, first_case).json()["authorized"] and not sent

        start = Barrier(2)

        def submit_first():
            start.wait(timeout=5)
            return owner.post(live, json=body, headers=key())

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [
                future.result(timeout=10)
                for future in (pool.submit(submit_first), pool.submit(submit_first))
            ]
        assert all(attempt.status_code == 202 for attempt in attempts), [
            (attempt.status_code, attempt.json()) for attempt in attempts
        ]
        assert sorted(attempt.json()["created"] for attempt in attempts) == [
            False,
            True,
        ]
        first_id = uuid.UUID(attempts[0].json()["id"])
        assert attempts[1].json()["id"] == str(first_id) and sent == [first_case]
        assert preview(one, first_case).json()["slot_used"]
        assert preview(one, second_case).status_code == 422
        assert "answer" not in owner.get(live).json()["items"][-1]

        def operator(action, attempt, *args):
            monkeypatch.setattr(sys, "argv", ["review", action, str(attempt), *args])
            v27_batch.main()

        with pytest.raises(SystemExit):
            operator("show", first_id)
        monkeypatch.setenv("VISION_V27_LEAD_REVIEW", "YES")
        operator("show", first_id)
        first_record = json.loads(capsys.readouterr().out)
        assert first_record["status"] == "pending_review"
        assert first_record["request_digest"] == body["request_digest"]
        with engine.connect() as connection:
            assert (
                v27_batch.review_row(connection, batch, first_id)["request_digest"]
                != body["request_digest"]
            )
        with pytest.raises(SystemExit):
            operator(
                "approve",
                first_id,
                "--sha256",
                "c" * 64,
                "--note",
                "offline human-review fixture",
            )
        assert preview(one, second_case).status_code == 422
        operator(
            "approve",
            first_id,
            "--sha256",
            first_record["response_digest"],
            "--note",
            "offline human-review fixture",
        )
        assert owner.get(live).json()["items"][-1]["status"] == "approved"

        second = allow(one, second_case)
        assert preview(create_run("sample-1"), second_case).status_code == 422
        second_binding = authorized_rows[second_case]
        assert second_binding["first_attempt_id"] == str(first_id)
        assert (
            second_binding["first_response_digest"] == first_record["response_digest"]
        )
        assert (
            offered[second_case]["payload"]["prior_turn"]["answer"]
            == first_record["response"]["text"]
        )
        assert (
            offered[second_case]["payload"]["source_clarification"]
            == SOURCE_CLARIFICATIONS[second_case]
        )
        authorized_rows[second_case] = {
            **second_binding,
            "first_attempt_id": str(historic),
        }
        write_permit()
        assert owner.post(live, json=second, headers=key()).status_code == 403
        authorized_rows[second_case] = second_binding
        write_permit()
        second_call = owner.post(live, json=second, headers=key())
        assert second_call.status_code == 202, second_call.text
        assert sent == [first_case, second_case]
        second_id = second_call.json()["id"]
        operator("show", second_id)
        second_record = json.loads(capsys.readouterr().out)
        assert second_record["status"] == "pending_review"
        operator(
            "approve",
            second_id,
            "--sha256",
            second_record["response_digest"],
            "--note",
            "offline human-review fixture",
        )
        assert [
            item["status"]
            for item in owner.get(live).json()["items"]
            if item.get("v27_batch")
        ] == ["approved", "approved"]

        live_two = two[0] + "/grounded-followups"
        timeout = allow(two, "V19-N03")
        assert (
            offered["V19-N03"]["payload"]["source_clarification"]
            == SOURCE_CLARIFICATIONS["V19-N03"]
        )
        result = owner.post(live_two, json=timeout, headers=key()).json()
        assert owner.get(live_two).json()["items"][-1]["status"] == "unknown"
        assert owner.post(live_two, json=timeout, headers=key()).json() == {
            "id": result["id"],
            "created": False,
            "status": "unknown",
        }
        assert (
            owner.post(live_two + "/recovery", json={}, headers=key()).status_code
            == 403
        )
        replacement = create_run("sample-2")
        new_preview = preview(replacement, "V19-N03").json()
        assert new_preview["slot_used"] and not new_preview["authorized"]
        authorized_rows["V19-N03"] = {
            k: v for k, v in new_preview["v27_batch"].items() if k != "batch_id"
        }
        write_permit()
        changed = {
            **timeout,
            "body_key": replacement[1],
            "request_digest": new_preview["request_digest"],
        }
        assert (
            owner.post(
                replacement[0] + "/grounded-followups", json=changed, headers=key()
            ).status_code
            == 409
        )

        refuse = allow(two, "V19-N04")
        rejected_id = owner.post(live_two, json=refuse, headers=key()).json()["id"]
        operator("show", rejected_id)
        rejecting = json.loads(capsys.readouterr().out)
        operator(
            "reject",
            rejected_id,
            "--sha256",
            rejecting["response_digest"],
            "--note",
            "offline rejection fixture",
        )
        assert (
            owner.post(live_two, json=refuse, headers=key()).json()["status"]
            == "rejected"
        )
        assert "answer" not in owner.get(live_two).json()["items"][-1]
        four = create_run("sample-4")
        guided_case = "V19-N08"
        guided = allow(four, guided_case)
        binding = authorized_rows[guided_case]
        old_wire = service.request_digest(offered[guided_case]["payload"])
        assert old_wire != guided["request_digest"]
        previous_n08 = uuid.uuid4()
        previous_batch = {**offered[guided_case]["v27_batch"], "batch_id": str(uuid.uuid4())}
        snapshot = {"payload": offered[guided_case]["payload"], "v27_batch": previous_batch}
        with engine.begin() as connection:
            previous_n08_row = connection.execute(text("""
                INSERT INTO vision_grounded_followups AS t
                  (id,owner_id,run_id,body_key,operation_id,question,contract_version,request_digest,source_snapshot,status,provider_http,error_code)
                VALUES (:id,:owner,:run,:body,:op,:question,:version,:digest,CAST(:snapshot AS jsonb),'failed',200,'invalid_response:v27_score_display_invalid')
                RETURNING to_jsonb(t)
            """), {
                "id": previous_n08, "owner": binding["owner_id"], "run": binding["run_id"],
                "body": four[1], "op": uuid.uuid4(), "question": guided["question"], "version": VERSION,
                "digest": v27_batch.claim_digest(previous_batch), "snapshot": json.dumps(snapshot),
            }).scalar_one()
        authorized_rows[guided_case] = {**binding, "request_digest": old_wire}
        write_permit()
        live_four = four[0] + "/grounded-followups"
        assert owner.post(live_four, json=guided, headers=key()).status_code == 403
        authorized_rows[guided_case] = binding
        write_permit()
        assert owner.post(live_four, json={**guided, "request_digest": old_wire}, headers=key()).status_code == 409
        call = owner.post(live_four, json=guided, headers=key())
        assert call.status_code == 202
        guided_id = call.json()["id"]
        operator("show", guided_id)
        private = json.loads(capsys.readouterr().out)
        assert private["status"] == "pending_review"
        assert private["request_digest"] == guided["request_digest"]
        assert private["response"]["text"].startswith("1. ") and "。2. " in private["response"]["text"]
        history, pending = owner.get(live_four).json()["items"]
        assert (history["id"], history["status"]) == (str(previous_n08), "failed")
        assert (pending["id"], pending["status"]) == (guided_id, "pending_review")
        assert "answer" not in history and "answer" not in pending
        operator("approve", guided_id, "--sha256", private["response_digest"], "--note", "offline review")
        published = owner.get(live_four).json()["items"][-1]
        assert published["answer"] == private["response"]
        assert published["sources"]["evidence"][0]["score"] == 0.1

        assert sent == [first_case, second_case, "V19-N03", "V19-N04", guided_case]
        manifest.unlink()
        with pytest.raises(service.GroundedError) as revoked:
            service.send(
                offered[first_case]["payload"],
                transport=mock,
                v27_binding=offered[first_case]["v27_batch"],
            )
        assert revoked.value.code == "not_authorized" and len(sent) == 5
        with engine.begin() as connection:
            assert (
                connection.execute(
                    text(
                        "SELECT to_jsonb(t) FROM vision_grounded_followups t WHERE id=:id"
                    ),
                    {"id": historic},
                ).scalar_one()
                == legacy_before
            )
            assert connection.execute(
                text("SELECT to_jsonb(t) FROM vision_grounded_followups t WHERE id=:id"),
                {"id": previous_n08},
            ).scalar_one() == previous_n08_row
