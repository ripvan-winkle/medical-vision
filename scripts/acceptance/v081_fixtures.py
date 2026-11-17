#!/usr/bin/env python3
"""Seed a single local v0.8.1 review database with explicitly synthetic data.

Only loopback PostgreSQL port 15490 and paths inside the supplied runtime are
accepted. A pending journal blocks retry after interruption; no reset is done.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import (
    identity,
    image_routes,
    review_drafts,
    revision_checks,
    revisions,
)
from medical_vision_api.images import normalize_image
from medical_vision_api.run_contract import evidence_items

STAGES = ("prepare", "cv", "evidence", "explanation", "check")
ORIGIN = "http://127.0.0.1:15173"


def private_json(path: Path, value: object) -> None:
    temp = path.with_name(path.name + ".tmp")
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, indent=2)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def generate_image(
    path: Path, size: tuple[int, int], label: str, fmt: str = "PNG"
) -> None:
    im = Image.new("RGB", size, (11, 26, 71))
    draw = ImageDraw.Draw(im)
    draw.rectangle((4, 4, size[0] - 5, size[1] - 5), outline=(244, 221, 55), width=3)
    draw.text((12, 12), label, fill=(255, 255, 255))
    im.save(path, format=fmt)


def check_runtime(root: Path) -> tuple[Path, Path, str]:
    root = root.resolve()
    url = os.environ.get("VISION_DATABASE_URL", "")
    parsed = make_url(url)
    if (
        parsed.drivername != "postgresql+psycopg"
        or parsed.host not in ("127.0.0.1", "localhost")
        or parsed.port != 15490
    ):
        raise RuntimeError(
            "Refusing database: expected isolated loopback PostgreSQL port 15490"
        )
    image_root = Path(os.environ.get("VISION_IMAGE_ROOT", "")).resolve()
    manifest = Path(os.environ.get("VISION_SAMPLE_MANIFEST", "")).resolve()
    if (
        not image_root.is_relative_to(root)
        or not manifest.is_relative_to(root)
        or image_root == root
    ):
        raise RuntimeError("Refusing paths outside the isolated runtime")
    image_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    manifest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    return image_root, manifest, url


def ensure_response(response, status: int):
    if response.status_code != status:
        raise RuntimeError(f"fixture service step failed: HTTP {response.status_code}")
    return response.json()


def add_private_image(
    conn,
    root: Path,
    owner: uuid.UUID,
    label: str,
    source: Path,
    *,
    run_kind: str | None = None,
):
    raw = source.read_bytes()
    normalized = normalize_image(raw)
    source_hash = hashlib.sha256(raw).hexdigest()
    saved_hash = hashlib.sha256(normalized.content).hexdigest()
    input_id, record_id = uuid.uuid4(), uuid.uuid4()
    key = secrets.token_hex(16)
    file = root / f"{key}.png"
    fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(normalized.content)
    conn.execute(
        text(
            "INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload',:label,'未知（合成素材）',:input,:saved,:width,:height,:bytes,:key)"
        ),
        {
            "id": input_id,
            "owner": owner,
            "label": label,
            "input": source_hash,
            "saved": saved_hash,
            "width": normalized.width,
            "height": normalized.height,
            "bytes": len(normalized.content),
            "key": key,
        },
    )
    conn.execute(
        text(
            "INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)"
        ),
        {"id": record_id, "owner": owner, "input": input_id},
    )
    entry = {
        "input_id": str(input_id),
        "record_id": str(record_id),
        "record_route": f"/records/{record_id}",
        "private_image_path": str(file),
        "synthetic": True,
    }
    if run_kind is None:
        return entry
    run = uuid.uuid4()
    values = [0.12, 0.23, None if run_kind == "missing_score" else 0.34, 0.45, 0.56]
    items = evidence_items(values)
    originals = [{**x, "text": "合成测试原稿，仅验证界面流程。"} for x in items]
    fail = (
        run_kind.removeprefix("fail_")
        if run_kind.startswith("fail_")
        else "explanation"
        if run_kind == "partial"
        else None
    )
    fail_pos = STAGES.index(fail) if fail in STAGES else None
    status = "failed" if fail_pos is not None else "succeeded"
    conn.execute(
        text(
            "INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:id,:record,:owner,:status)"
        ),
        {"id": run, "record": record_id, "owner": owner, "status": status},
    )
    for i, name in enumerate(STAGES):
        stage_status = (
            "succeeded"
            if fail_pos is None or i < fail_pos
            else "failed"
            if i == fail_pos
            else "queued"
        )
        result = ({
            "prepare": {"synthetic": True},
            "cv": {"scores": values, "model": "synthetic-preset", "preprocessing": "synthetic-preset"},
            "evidence": {"items": items},
            "explanation": {"items": originals, "source": "synthetic_stub", "model": "synthetic-preset", "provider": "local-test", "prompt_version": "synthetic-v1"},
            "check": {"issues": [], "version": "reference-score-check-v1"},
        }.get(name, {}) if stage_status == "succeeded" else {})
        conn.execute(
            text(
                "INSERT INTO vision_research_stages(run_id,name,position,status,result,error_code) VALUES(:run,:name,:position,:status,CAST(:result AS jsonb),:error)"
            ),
            {
                "run": run,
                "name": name,
                "position": i + 1,
                "status": stage_status,
                "result": json.dumps(result, ensure_ascii=False),
                "error": "synthetic_test_failure" if stage_status == "failed" else None,
            },
        )
    if fail_pos is None or fail_pos > STAGES.index("evidence"):
        conn.execute(
            text(
                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:run,:input,:saved,'synthetic-preset','synthetic-preset',true,CAST(:items AS jsonb))"
            ),
            {
                "run": run,
                "input": source_hash,
                "saved": saved_hash,
                "items": json.dumps(items, ensure_ascii=False),
            },
        )
    entry.update(run_id=str(run), route=f"/runs/{run}", synthetic_state=run_kind)
    return entry


def seed(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)
    root = root.resolve()
    image_root, manifest, url = check_runtime(root)
    lock_fd = os.open(root / ".fixture.lock", os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(lock_fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        engine = create_engine(url)
        marker, pending = root / ".fixtures-ready.json", root / ".fixtures-pending.json"
        try:
            if marker.exists():
                if (
                    pending.exists()
                    or not (root / "accounts.json").is_file()
                    or not (root / "scenes.json").is_file()
                ):
                    raise RuntimeError(
                        "Fixture marker incomplete; manual review required"
                    )
                state = json.loads(marker.read_text())
                with engine.connect() as conn:
                    count = conn.execute(
                        text("SELECT count(*) FROM vision_users WHERE id=:id"),
                        {"id": uuid.UUID(state["admin_id"])},
                    ).scalar_one()
                if count != 1:
                    raise RuntimeError(
                        "Fixture marker belongs to a different database; refusing to modify"
                    )
                print("Synthetic fixture already initialized; existing data preserved")
                return
            if (
                pending.exists()
                or (root / "accounts.json").exists()
                or (root / "scenes.json").exists()
            ):
                raise RuntimeError(
                    "Partial fixture initialization detected; refusing to overwrite"
                )
            with engine.connect() as conn:
                occupied = conn.execute(
                    text(
                        "SELECT (SELECT count(*) FROM vision_users)+(SELECT count(*) FROM vision_image_records)+(SELECT count(*) FROM vision_research_runs)"
                    )
                ).scalar_one()
            if occupied:
                raise RuntimeError("Isolated database is not empty; refusing to seed")
            private_json(
                pending,
                {
                    "state": "initializing",
                    "started_at": datetime.now(UTC).isoformat(),
                    "policy": "do not reset or overwrite",
                },
            )
            materials = root / "materials"
            materials.mkdir(mode=0o700, exist_ok=True)
            sample_entries = []
            samples = []
            for i in range(1, 6):
                path = manifest.parent / f"synthetic-sample-{i}.png"
                if path.exists():
                    raise RuntimeError(
                        "Synthetic sample already exists; partial initialization"
                    )
                generate_image(
                    path, (340 + i * 2, 240 + i * 3), f"SYNTHETIC SAMPLE {i}"
                )
                data = path.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                sample_entries.append(
                    {
                        "id": f"sample-{i}",
                        "label": f"合成测试样例 {i}",
                        "approved": True,
                        "path": path.name,
                        "sha256": digest,
                        "input_sha256": digest,
                        "view_evidence": "未知（合成测试）",
                        "processing": "合成图，仅用于界面和流程验证",
                    }
                )
                samples.append(str(path))
            private_json(manifest, sample_entries)
            paths = {}
            for name, size, fmt in (
                ("png", (320, 240), "PNG"),
                ("jpeg", (320, 240), "JPEG"),
                ("wide", (480, 240), "PNG"),
                ("tall", (240, 480), "PNG"),
                ("square", (320, 320), "PNG"),
            ):
                path = materials / (name + (".jpg" if fmt == "JPEG" else ".png"))
                generate_image(path, size, "SYNTHETIC " + name.upper(), fmt)
                paths[name] = str(path)
            bad = materials / "invalid.png"
            bad.write_bytes(b"not an image; synthetic negative fixture")
            paths["bad"] = str(bad)
            oversized = materials / "over-10mib.png"
            with oversized.open("wb") as output: output.truncate(10 * 1024 * 1024 + 1)
            paths["oversized"] = str(oversized)
            accounts = {
                name: {
                    "username": "review_" + name,
                    "password": secrets.token_urlsafe(24),
                }
                for name in ("admin", "a", "b", "activation")
            }
            ids = {name: uuid.uuid4() for name in ("admin", "a", "b")}
            records = {}
            with engine.begin() as conn:
                for name in ("admin", "a", "b"):
                    conn.execute(
                        text(
                            "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)"
                        ),
                        {
                            "id": ids[name],
                            "name": accounts[name]["username"],
                            "role": "admin" if name == "admin" else "user",
                            "password": identity.hash_password(
                                accounts[name]["password"]
                            ),
                        },
                    )
                for kind in (
                    "success",
                    "missing_score",
                    "partial",
                    "fail_prepare",
                    "fail_cv",
                    "fail_evidence",
                    "fail_explanation",
                    "fail_check",
                    "draft",
                    "conflict",
                    "history",
                    "long_report",
                    "short_report",
                    "missing_image",
                ):
                    records[kind] = add_private_image(
                        conn,
                        image_root,
                        ids["a"],
                        "合成测试·" + kind,
                        Path(paths["png"]),
                        run_kind=kind,
                    )
                for n in range(8):
                    records[f"pagination_{n + 1}"] = add_private_image(
                        conn,
                        image_root,
                        ids["a"],
                        f"合成分页记录 {n + 1}",
                        Path(paths["png"]),
                    )
            os.environ["VISION_TRUSTED_ORIGIN"] = ORIGIN
            os.environ["VISION_LOCAL_HTTP"] = "1"
            app = FastAPI()
            app.state.engine = engine
            for router in (
                identity.router,
                image_routes.router,
                review_drafts.router,
                revisions.router,
                revision_checks.router,
            ):
                app.include_router(router)
            with TestClient(app, headers={"Origin": ORIGIN}) as client:
                ensure_response(
                    client.post("/api/auth/login", json=accounts["admin"]), 200
                )
                invitation = ensure_response(
                    client.post(
                        "/api/users/invite",
                        json={
                            "username": accounts["activation"]["username"],
                            "role": "user",
                        },
                    ),
                    200,
                )
                accounts["activation"]["code"] = invitation["code"]
                ensure_response(client.post("/api/auth/logout"), 200)
                ensure_response(client.post("/api/auth/login", json=accounts["a"]), 200)
                for name in ("draft", "conflict"):
                    run = records[name]["run_id"]
                    draft = ensure_response(
                        client.get(f"/api/research-runs/{run}/draft"), 200
                    )
                    content = {
                        f"E{i}": {
                            "text": f"合成草稿 {name} E{i}",
                            "opinion": "未复核",
                            "reason": "",
                        }
                        for i in range(1, 6)
                    }
                    result = ensure_response(
                        client.put(
                            f"/api/research-runs/{run}/draft",
                            headers={"Idempotency-Key": str(uuid.uuid4())},
                            json={
                                "base": draft["base"],
                                "expected_revision": 0,
                                "items": content,
                                "note": "合成草稿，仅供发审验证",
                            },
                        ),
                        200,
                    )
                    records[name]["draft_receipt"] = result
                for name in ("history", "long_report", "short_report", "missing_image"):
                    run = records[name]["run_id"]
                    base = ensure_response(
                        client.get(f"/api/research-runs/{run}/revision-head"), 200
                    )["source_digest"]
                    head = None
                    outputs = []
                    for number in range(1, 3 if name == "history" else 2):
                        words = (
                            ("合成较长报告测试文字，仅用于分页和导出。" * 100)
                            if name == "long_report"
                            else f"合成{number}版复核文本。"
                        )
                        content = {
                            f"E{i}": {"text": words, "opinion": "认可", "reason": ""}
                            for i in range(1, 6)
                        }
                        result = ensure_response(
                            client.post(
                                f"/api/research-runs/{run}/revisions",
                                headers={"Idempotency-Key": str(uuid.uuid4())},
                                json={
                                    "base_revision_id": head,
                                    "source_digest": base,
                                    "items": content,
                                    "note": f"合成版本 {number}；仅作流程验证",
                                },
                            ),
                            201,
                        )
                        head = result["revision"]["id"]
                        work = revision_checks.claim(engine)
                        if (
                            not work
                            or str(work["id"]) != result["initial_check"]["attempt_id"]
                        ):
                            raise RuntimeError("Unexpected synthetic check queue")
                        issues = revision_checks.check_work(engine, work)
                        is_retry_fixture = name == "history" and number == 2
                        completed = (
                            revision_checks.complete(
                                engine, work, error="synthetic_test_failure"
                            )
                            if is_retry_fixture
                            else revision_checks.complete(engine, work, issues=issues)
                        )
                        if not completed:
                            raise RuntimeError("Synthetic check did not complete")
                        outputs.append(
                            {
                                "id": head,
                                "number": number,
                                "attempt_id": str(work["id"]),
                            }
                        )
                        if is_retry_fixture:
                            retry = ensure_response(
                                client.post(
                                    f"/api/research-runs/{run}/revisions/{head}/check-attempts",
                                    headers={"Idempotency-Key": str(uuid.uuid4())},
                                    json={"expected_attempt_id": str(work["id"])},
                                ),
                                202,
                            )
                            second = revision_checks.claim(engine)
                            if (
                                not second
                                or str(second["id"]) != retry["attempt_id"]
                                or not revision_checks.complete(
                                    engine,
                                    second,
                                    issues=revision_checks.check_work(engine, second),
                                )
                            ):
                                raise RuntimeError(
                                    "Synthetic retry check did not complete"
                                )
                            outputs[-1]["retry_attempt_id"] = str(second["id"])
                    records[name]["revisions"] = outputs
            from v081_history import import_history
            historical = import_history(engine, image_root, ids["a"], root)
            missing = Path(records["missing_image"]["private_image_path"])
            held = missing.with_suffix(".held")
            missing.rename(held)
            records["missing_image"]["private_held_path"] = str(held)
            scenes = {
                "classification": "Synthetic UI fixtures plus separately labelled imported historical real evidence; no new model/external execution",
                "historical_real": historical,
                "S01": {
                    "status": "READY",
                    "actors": ["admin", "a", "b", "activation"],
                    "route": "/login",
                    "action": "登录、一次性开通、异号隔离",
                    "boundary": "账号与图片为隔离合成数据",
                },
                "S02": {
                    "status": "READY",
                    "route": "/",
                    "samples": samples,
                    "materials": paths,
                    "action": "查看五样例、上传 PNG/JPEG/坏文件及三比例图",
                    "boundary": "全部合成，不替代真实影像准入",
                },
                "S03": {
                    "status": "READY",
                    "ports": {"candidate": 15190, "missing": 15191, "invalid": 15192},
                    "route": "/",
                    "action": "选择相同输入并对比三种配置",
                    "boundary": "仅由 Lead 配置的隔离服务控制，未运行 CV",
                },
                "S04": {
                    "status": "READY",
                    "runs": {
                        name: records[name]
                        for name in (
                            "success",
                            "missing_score",
                            "partial",
                            "fail_prepare",
                            "fail_cv",
                            "fail_evidence",
                            "fail_explanation",
                            "fail_check",
                        )
                    },
                    "action": "分别打开合成状态 Run",
                    "boundary": "阶段与结果为预置合成，不是模型执行",
                },
                "S05": {
                    "status": "PARTIAL",
                    "runs": {name: records[name] for name in ("draft", "conflict")},
                    "action": "已同步草稿可直接查看；同账号双页修改可触发冲突",
                    "pending": [
                        "未同步草稿需用户在当前页输入",
                        "未知回执需 Lead 的故障控制器",
                    ],
                    "boundary": "不预称故障已触发",
                },
                "S06": {
                    "status": "READY",
                    "runs": {
                        name: records[name]
                        for name in (
                            "history",
                            "long_report",
                            "short_report",
                            "missing_image",
                        )
                    },
                    "action": "查看正式版本、同版多 Check、长短报告和缺图",
                    "boundary": "版本和检查由真实应用服务生成；合成内容不代表医学判断",
                },
                "S07": {
                    "status": "PARTIAL",
                    "route": "/records",
                    "a_min_records": 22,
                    "b_records": 0,
                    "pending": ["服务失败、到期、重启由 Lead 隔离故障控制器触发"],
                    "boundary": "B 仅为本环境新账号，不能影响既有 B 站",
                },
            }
            private_json(root / "accounts.json", accounts)
            private_json(root / "scenes.json", scenes)
            # Publish completion only after all state and mappings are durable.
            private_json(
                marker,
                {
                    "admin_id": str(ids["admin"]),
                    "schema": 1,
                    "completed_at": datetime.now(UTC).isoformat(),
                },
            )
            pending.unlink()
            print("Synthetic review fixtures seeded; see private runtime mappings")
        finally:
            engine.dispose()


def main() -> None:
    if len(sys.argv) != 3 or sys.argv[1] != "seed":
        raise SystemExit("Usage: v081_fixtures.py seed <runtime-dir>")
    try:
        seed(Path(sys.argv[2]))
    except Exception as exc:
        # Avoid logging database URLs, credentials, environment values, or raw errors.
        if isinstance(exc, RuntimeError):
            print(str(exc), file=sys.stderr)
        else:
            print(
                f"Fixture initialization failed ({type(exc).__name__}); inspect isolated state before retry",
                file=sys.stderr,
            )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
