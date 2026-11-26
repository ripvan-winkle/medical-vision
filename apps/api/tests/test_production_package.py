"""Production contract tests: fake assets and an explicitly isolated PG only."""

import hashlib
import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import production_assets, production_capacity
from medical_vision_api.production_permits import PersistentExternalPermit, grant
from medical_vision_api.research import evidence_fingerprint
from medical_vision_api.run_contract import evidence_items


def test_asset_validation_pins_manifest_and_all_five_samples_without_reading_weights(
    tmp_path, monkeypatch
):
    manifest = tmp_path / "model.json"
    manifest.write_bytes(b"synthetic manifest")
    weights = tmp_path / "weights.pt"
    weights.write_bytes(b"sentinel weights")
    samples = []
    pins = {}
    for i in range(1, 6):
        file = tmp_path / f"{i}.png"
        file.write_bytes(f"synthetic image {i}".encode())
        saved = hashlib.sha256(file.read_bytes()).hexdigest()
        source = f"{i:064x}"
        pins[f"sample-{i}"] = (source, saved)
        samples.append(
            {
                "id": f"sample-{i}",
                "path": file.name,
                "input_sha256": source,
                "sha256": saved,
                "approved": True,
            }
        )
    catalog = tmp_path / "samples.json"
    catalog.write_text(json.dumps(samples))
    monkeypatch.setattr(production_assets, "REGISTERED_SAMPLE_HASHES", pins)
    monkeypatch.setattr(
        production_assets,
        "MANIFEST_SHA256",
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
    )
    monkeypatch.setenv("VISION_V03_CV_MANIFEST", str(manifest))
    monkeypatch.setenv("VISION_V03_CV_WEIGHTS", str(weights))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", str(catalog))
    original = Path.read_bytes

    def guarded(path):
        assert path != weights, "weight bytes must not be read during startup"
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    production_assets.validate_assets()
    (tmp_path / "1.png").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Unrecognized sample"):
        production_assets.validate_assets()


def test_capacity_config_and_disabled_local_mode(monkeypatch):
    monkeypatch.delenv("VISION_RUN_CAPACITY", raising=False)
    assert production_capacity.capacity() is None
    for value in ("0", "17", "invalid"):
        monkeypatch.setenv("VISION_RUN_CAPACITY", value)
        with pytest.raises(ValueError):
            production_capacity.capacity()


@pytest.fixture
def engine():
    url = os.environ.get("VISION_PRODUCTION_TEST_URL")
    if not url:
        pytest.skip("requires isolated production test PostgreSQL on 15520")
    parsed = make_url(url)
    assert (parsed.host, parsed.port, parsed.database) == (
        "127.0.0.1",
        15520,
        "vision_app",
    )
    instance = create_engine(url, pool_size=10)
    yield instance
    instance.dispose()


def seed_run(engine):
    owner, image, record, run, attempt = [uuid.uuid4() for _ in range(5)]
    items = evidence_items([0.1, 0.2, None, 0.4, 0.5])
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO vision_users(id,username,role) VALUES(:id,:name,'user')"),
            {"id": owner, "name": f"prodtest_{owner.hex}"},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','test','test',:hash,:hash,1,1,1,:key)"
            ),
            {"id": image, "owner": owner, "hash": "a" * 64, "key": uuid.uuid4().hex},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"
            ),
            {"id": record, "owner": owner, "input": image},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:id,:record,:owner,'running')"
            ),
            {"id": run, "record": record, "owner": owner},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_stages(run_id,name,position,status,current_attempt_id) VALUES(:run,'explanation',1,'running',:attempt)"
            ),
            {"run": run, "attempt": attempt},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_attempts(id,run_id,stage_name,status) VALUES(:attempt,:run,'explanation','running')"
            ),
            {"attempt": attempt, "run": run},
        )
        conn.execute(
            text(
                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:run,:hash,:hash,'fixture','fixture',true,CAST(:items AS jsonb))"
            ),
            {
                "run": run,
                "hash": "a" * 64,
                "items": json.dumps(items, ensure_ascii=False),
            },
        )
    return run, attempt, items


def test_single_use_permit_is_durable_and_bound_to_attempt_and_evidence(engine):
    run, attempt, items = seed_run(engine)
    permit = PersistentExternalPermit(lambda: engine)
    assert not permit.consume(run, items)
    with pytest.raises(ValueError):
        grant(engine, run, "0" * 64)
    grant(engine, run, evidence_fingerprint(items))
    changed = evidence_items([0.3, 0.2, None, 0.4, 0.5])
    assert not permit.consume(run, changed)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: permit.consume(run, items), range(2)))
    assert sorted(results) == [False, True]
    assert not PersistentExternalPermit(lambda: engine).consume(run, items)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT attempt_id,consumed_at FROM vision_external_permits WHERE run_id=:run"
            ),
            {"run": run},
        ).one()
    assert row.attempt_id == attempt and row.consumed_at is not None
    # A later manual grant cannot be reused by the already-consumed Attempt.
    grant(engine, run, evidence_fingerprint(items))
    assert not permit.consume(run, items)
    next_attempt = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_research_attempts(id,run_id,stage_name,status) VALUES(:attempt,:run,'explanation','running')"
            ),
            {"attempt": next_attempt, "run": run},
        )
        conn.execute(
            text(
                "UPDATE vision_research_stages SET current_attempt_id=:attempt WHERE run_id=:run AND name='explanation'"
            ),
            {"attempt": next_attempt, "run": run},
        )
    assert permit.consume(run, items)


def test_global_capacity_blocks_when_active_and_execution_lock_serializes(
    engine, monkeypatch
):
    monkeypatch.setenv("VISION_RUN_CAPACITY", "1")
    seed_run(engine)
    with engine.begin() as conn, pytest.raises(HTTPException) as error:
        production_capacity.admit(conn)
    assert error.value.status_code == 429
    first_inside, release, second_inside = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
    )

    def first():
        with production_capacity.execution_slot(engine):
            first_inside.set()
            assert release.wait(3)

    def second():
        assert first_inside.wait(3)
        with production_capacity.execution_slot(engine):
            second_inside.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(first)
        b = pool.submit(second)
        assert first_inside.wait(3)
        assert not second_inside.wait(0.2)
        release.set()
        a.result(timeout=3)
        b.result(timeout=3)
    assert second_inside.is_set()


def test_concurrent_admission_has_a_global_bound(engine, monkeypatch):
    runs = [seed_run(engine)[0] for _ in range(4)]
    with engine.begin() as conn:
        for run in runs:
            conn.execute(
                text("UPDATE vision_research_runs SET status='failed' WHERE id=:run"),
                {"run": run},
            )
        existing = conn.execute(
            text(
                "SELECT count(*) FROM vision_research_runs WHERE status IN ('queued','running')"
            )
        ).scalar_one()
    assert existing + 2 <= 16
    monkeypatch.setenv("VISION_RUN_CAPACITY", str(existing + 2))

    def enter(run):
        try:
            with engine.begin() as conn:
                production_capacity.admit(conn)
                conn.execute(
                    text(
                        "UPDATE vision_research_runs SET status='queued' WHERE id=:run"
                    ),
                    {"run": run},
                )
            return "accepted"
        except HTTPException as exc:
            assert exc.status_code == 429
            return "busy"

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(enter, runs))
    assert results.count("accepted") == 2
    assert results.count("busy") == 2
    with engine.begin() as conn:
        for run in runs:
            conn.execute(
                text("UPDATE vision_research_runs SET status='failed' WHERE id=:run"),
                {"run": run},
            )


def test_production_factory_fails_closed_and_does_not_enable_external_by_default(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from medical_vision_api import production

    secret = tmp_path / "password"
    secret.write_text("synthetic-db-password")
    monkeypatch.setenv("VISION_DATABASE_PASSWORD_FILE", str(secret))
    monkeypatch.delenv("VISION_DATABASE_URL", raising=False)
    monkeypatch.setenv("VISION_TRUSTED_ORIGIN", "https://vision.winklelabs.com")
    monkeypatch.setenv("VISION_LOCAL_HTTP", "0")
    monkeypatch.setenv("VISION_RUN_CAPACITY", "3")
    monkeypatch.setenv("VISION_EXPLANATION_ENABLED", "0")
    for name in (
        "VISION_IMAGE_ROOT",
        "VISION_SAMPLE_MANIFEST",
        "VISION_V03_CV_PYTHON",
        "VISION_V03_CV_MANIFEST",
        "VISION_V03_CV_WEIGHTS",
        "VISION_CV_WORKER",
    ):
        monkeypatch.setenv(name, str(tmp_path / "fixture"))
    worker = tmp_path / "worker.py"
    worker.write_text("synthetic")
    executable = tmp_path / "python"
    executable.write_text("synthetic")
    executable.chmod(0o700)
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_V03_CV_PYTHON", str(executable))
    monkeypatch.setenv("VISION_CV_WORKER", str(worker))
    for name in (
        "VISION_V03_TEST_IMAGE_HASHES",
        "VISION_V03_TEST_FAIL_STAGE",
        "VISION_V03_INTEGRATION_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(production, "validate_assets", lambda: None)
    from medical_vision_api.invited_learning import CONFIG_KEY, PRODUCTION_CONFIG_KEY

    def fake_app(config, *, generation_services):
        return SimpleNamespace(state=SimpleNamespace(
            explanation_service=None, generation_services=generation_services,
        ))

    monkeypatch.setattr(production, "create_app", fake_app)
    monkeypatch.delenv(PRODUCTION_CONFIG_KEY, raising=False)
    monkeypatch.delenv("VISION_KNOWLEDGE_SUBMISSION_ENABLED", raising=False)
    monkeypatch.setenv(CONFIG_KEY, "/unrelated-local-config")
    default = production.create_production_app().state
    assert default.explanation_service is None and default.generation_services is None
    assert default.knowledge_submission_enabled is True
    assert not getattr(default, "knowledge_followup_required", False)

    qwen = tmp_path / "qwen.env"
    qwen.write_text(
        "VISION_EXPLAINER_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1\n"
        "VISION_EXPLAINER_MODEL=qwen-fixture\n"
        "VISION_EXPLAINER_API_KEY=fixture-only\n"
    )
    qwen.chmod(0o600)
    followups = tmp_path / "followups.json"
    followups.write_text(json.dumps({"qwen_env_file": str(qwen)}))
    followups.chmod(0o600)
    monkeypatch.setenv(PRODUCTION_CONFIG_KEY, str(followups))
    enabled = production.create_production_app().state
    assert enabled.explanation_service is None
    assert enabled.generation_services.private_learning_only
    assert enabled.generation_services.configured("qwen")
    assert enabled.generation_services.vision_knowledge is None
    monkeypatch.setenv("VISION_KNOWLEDGE_SUBMISSION_ENABLED", "0")
    assert production.create_production_app().state.knowledge_submission_enabled is False
    monkeypatch.setenv("VISION_KNOWLEDGE_SUBMISSION_ENABLED", "invalid")
    with pytest.raises(ValueError, match="Invalid knowledge submission configuration"):
        production.create_production_app()
    monkeypatch.delenv("VISION_KNOWLEDGE_SUBMISSION_ENABLED")
    qwen.chmod(0o644)
    with pytest.raises(ValueError, match="Invalid private production follow-up configuration"):
        production.create_production_app()
    monkeypatch.setenv("VISION_LOCAL_HTTP", "1")
    with pytest.raises(ValueError, match="HTTPS"):
        production.create_production_app()
    monkeypatch.setenv("VISION_LOCAL_HTTP", "0")
    monkeypatch.setenv("VISION_V03_TEST_IMAGE_HASHES", "fixture")
    with pytest.raises(ValueError, match="forbidden"):
        production.create_production_app()


def test_production_knowledge_requires_a_tls_origin_and_private_signing_files(tmp_path):
    from medical_vision_api.invited_learning import load_invitation

    material = tmp_path / "query.json"
    handoff = {"actor_signing": "11" * 32, "api_loopback": "http://127.0.0.1:56503"}
    material.write_text(json.dumps({**handoff, "query": "a" * 32}))
    material.chmod(0o600)
    scope = tmp_path / "scope"
    scope.write_text("22" * 32)
    scope.chmod(0o600)
    config = tmp_path / "config.json"
    config.touch(mode=0o600)
    required = {"knowledge_client_file": str(material), "scope_secret_file": str(scope)}

    for value in ({}, {"knowledge_base_url": "http://127.0.0.1:56503"},
                  {"knowledge_base_url": "https://knowledge.internal.test/path"},
                  {"knowledge_base_url": "https://user@knowledge.internal.test"},
                  {"knowledge_base_url": "https://knowledge.internal.test?query=test"},
                  {"knowledge_base_url": "https://knowledge.internal.test:0"},
                  {"knowledge_base_url": "https://knowledge.internal.test:99999"}):
        config.write_text(json.dumps({**required, **value}))
        with pytest.raises(ValueError, match="Invalid private production follow-up configuration"):
            load_invitation(config, production=True)

    config.write_text(json.dumps({**required, "knowledge_base_url": "https://knowledge.internal.test:8443/"}))
    services = load_invitation(config, production=True)
    assert services.vision_knowledge.base_url == "https://knowledge.internal.test:8443"
    assert services.qwen is None
    material.write_text(json.dumps({**handoff, "query": "a" * 31}))
    with pytest.raises(ValueError, match="Invalid private production follow-up configuration"):
        load_invitation(config, production=True)
    material.write_text(json.dumps({**handoff, "query": "a" * 32}))
    with pytest.raises(ValueError, match="Invalid private invited-learning configuration"):
        load_invitation(config)
    scope.chmod(0o644)
    with pytest.raises(ValueError, match="Invalid private production follow-up configuration"):
        load_invitation(config, production=True)


def test_overloaded_start_and_retry_return_429_without_partial_records(
    engine, monkeypatch
):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from medical_vision_api import research

    running, _, _ = seed_run(engine)
    retry_run, _, _ = seed_run(engine)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE vision_research_runs SET status='failed' WHERE id=:run"),
            {"run": retry_run},
        )
        owner = conn.execute(
            text("SELECT owner_id FROM vision_research_runs WHERE id=:run"),
            {"run": retry_run},
        ).scalar_one()
        old_record = conn.execute(
            text("SELECT record_id FROM vision_research_runs WHERE id=:run"),
            {"run": retry_run},
        ).scalar_one()
        input_id = conn.execute(
            text("SELECT input_id FROM vision_image_records WHERE id=:id"),
            {"id": old_record},
        ).scalar_one()
        new_input, new_record = uuid.uuid4(), uuid.uuid4()
        conn.execute(
            text(
                "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) SELECT :new,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,:key FROM vision_image_inputs WHERE id=:old"
            ),
            {"new": new_input, "old": input_id, "key": uuid.uuid4().hex},
        )
        conn.execute(
            text(
                "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"
            ),
            {"id": new_record, "owner": owner, "input": new_input},
        )
    monkeypatch.setenv("VISION_RUN_CAPACITY", "1")
    monkeypatch.setattr(research, "current", lambda request: {"id": owner})
    monkeypatch.setattr(research, "require_origin", lambda request: None)
    app = FastAPI()
    app.state.engine = engine
    app.state.explanation_service = None
    app.include_router(research.router)
    key = uuid.uuid4()
    with TestClient(app) as client:
        start = client.post(f"/api/image-records/{new_record}/run")
        retry = client.post(
            f"/api/research-runs/{retry_run}/retry",
            headers={"Idempotency-Key": str(key)},
        )
    assert start.status_code == retry.status_code == 429
    assert start.headers["retry-after"] == "30"
    with engine.connect() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM vision_research_runs WHERE record_id=:id"),
                {"id": new_record},
            ).scalar_one()
            == 0
        )
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM vision_research_retry_keys WHERE run_id=:run AND request_id=:key"
                ),
                {"run": retry_run, "key": key},
            ).scalar_one()
            == 0
        )
    assert running != retry_run
