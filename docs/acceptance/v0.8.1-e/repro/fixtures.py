"""Run against the disposable E supplement environment created by run.sh."""

import hashlib
import io
import json
import os
import secrets
import sys
import time
import uuid
from pathlib import Path

import httpx
from PIL import Image, ImageDraw
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api.identity import hash_password
from medical_vision_api.run_contract import evidence_items

WORK = Path(sys.argv[1]).resolve()
MODE = sys.argv[2]
SITE = "http://vision-v081-e-supp.localhost:15180"
DB = make_url(os.environ["VISION_DATABASE_URL"])
assert WORK.parent == Path("/tmp").resolve() and WORK.name.startswith("vision-e-supp.")
assert (DB.host, DB.port, DB.database) == ("127.0.0.1", 15480, "vision_app")


def dump(name, data):
    (WORK / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def load(name):
    return json.loads((WORK / name).read_text())


def http():
    return httpx.Client(
        base_url=SITE, headers={"Origin": SITE}, trust_env=False, timeout=20
    )


def login(client):
    client.post("/api/auth/login", json=load("user.json")).raise_for_status()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(client, method, url, **kwargs):
    return client.request(method, url, **kwargs).raise_for_status().json()


def formal_body(client, run_api, note, long=False):
    latest = checked(client, "GET", f"{run_api}/revision-head")
    items = {}
    for n in range(1, 6):
        beginning = f"第 {n} 项保存正文。"
        body = (
            beginning
            + "\n"
            + "这是一段用于验证长报告固定正文与滚动范围的合成内容。\n" * 32
            if long
            else beginning
        )
        items[f"E{n}"] = {"text": body, "opinion": "认可", "reason": ""}
    return {
        "base_revision_id": (latest["latest"] or {}).get("id"),
        "source_digest": latest["source_digest"],
        "items": items,
        "note": note,
    }


def create_run(client, engine, label):
    image = Image.new("RGB", (360, 225), "#182B3B")
    draw = ImageDraw.Draw(image)
    draw.rectangle((15, 15, 345, 210), outline="#b5dfff", width=5)
    draw.text((35, 30), f"SYNTHETIC E - {label.upper()}", fill="white")
    data = io.BytesIO()
    image.save(data, format="PNG")
    entry = checked(
        client,
        "POST",
        "/api/image-inputs",
        files={"file": ("synthetic.png", data.getvalue(), "image/png")},
    )
    input_id = entry["id"]
    details = checked(client, "GET", f"/api/image-inputs/{input_id}")
    record = checked(
        client,
        "POST",
        f"/api/image-inputs/{input_id}/confirm",
        json={"confirmed": True},
    )["id"]
    rows = evidence_items([0.123456789, 0.31, None, 0.54, 0.63])
    originals = [
        {**item, "text": "合成机器原稿，便于区分机器稿与人工稿。"} for item in rows
    ]
    run = str(uuid.uuid4())
    with engine.begin() as conn:
        params = {"run": run, "record": record}
        params["owner"] = conn.execute(
            text("SELECT id FROM vision_users WHERE username=:name"),
            {"name": load("user.json")["username"]},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:run,:record,:owner,'succeeded')"
            ),
            params,
        )
        for i, stage in enumerate(
            ("prepare", "cv", "evidence", "explanation", "check"), 1
        ):
            result = (
                {"items": originals, "source": "synthetic_stub"}
                if stage == "explanation"
                else {}
            )
            if stage == "check":
                result = {
                    "issues": [{"reference": "E1", "code": "numeric_text_review"}]
                }
            conn.execute(
                text(
                    "INSERT INTO vision_research_stages(run_id,name,position,status,result) VALUES(:run,:name,:i,'succeeded',CAST(:result AS jsonb))"
                ),
                {
                    "run": run,
                    "name": stage,
                    "i": i,
                    "result": json.dumps(result, ensure_ascii=False),
                },
            )
        conn.execute(
            text(
                "INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:run,:input,:saved,'synthetic-e-supp','synthetic-e-supp',true,CAST(:items AS jsonb))"
            ),
            {
                "run": run,
                "input": details["input_sha256"],
                "saved": details["saved_sha256"],
                "items": json.dumps(rows, ensure_ascii=False),
            },
        )
        key = conn.execute(
            text("SELECT storage_key FROM vision_image_inputs WHERE id=:id"),
            {"id": input_id},
        ).scalar_one()
    return {"run": run, "record": record, "imageKey": key}


def seed():
    engine = create_engine(DB)
    user = {
        "username": "synthetic_e_" + secrets.token_hex(6),
        "password": secrets.token_urlsafe(24),
    }
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password_hash)"
            ),
            {
                "id": uuid.uuid4(),
                "name": user["username"],
                "password_hash": hash_password(user["password"]),
            },
        )
    dump("user.json", user)
    with http() as client:
        login(client)
        fixture = {
            label: create_run(client, engine, label)
            for label in ("workspace", "empty", "receipt")
        }
        workspace = fixture["workspace"]
        run_api = f"/api/research-runs/{workspace['run']}"
        for index in (1, 2):
            body = formal_body(
                client,
                run_api,
                f"合成长报告版本 {index} 的已保存备注。",
                long=index == 2,
            )
            saved = checked(
                client,
                "POST",
                f"{run_api}/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            workspace[f"v{index}"] = saved["revision"]["id"]
            workspace[f"c{index}"] = saved["initial_check"]["attempt_id"]
    engine.dispose()
    dump("fixtures.json", fixture)
    print("Seeded three synthetic Runs and two saved revisions without model execution")


def replay():
    fixture = load("fixtures.json")["receipt"]
    run_api = f"/api/research-runs/{fixture['run']}"
    with http() as client:
        login(client)
        base = checked(client, "GET", f"{run_api}/draft")["base"]
        items = {
            f"E{n}": {"text": None, "opinion": "未复核", "reason": ""}
            for n in range(1, 6)
        }
        draft = {
            "base": base,
            "expected_revision": 0,
            "items": items,
            "note": "合成草稿已提交，故意替换成功回执。",
        }
        draft_key = str(uuid.uuid4())
        (WORK / "fail-draft").touch(exist_ok=False)
        response = client.put(
            f"{run_api}/draft", json=draft, headers={"Idempotency-Key": draft_key}
        )
        assert response.status_code == 503
        receipt = checked(client, "GET", f"{run_api}/draft-operations/{draft_key}")
        assert receipt["outcome"] == "applied"
        assert (
            checked(client, "GET", f"{run_api}/draft")["draft"]["content"]["note"]
            == draft["note"]
        )
        body = formal_body(client, run_api, "合成正式保存已提交，故意替换成功回执。")
        save_key = str(uuid.uuid4())
        (WORK / "fail-revision").touch(exist_ok=False)
        response = client.post(
            f"{run_api}/revisions", json=body, headers={"Idempotency-Key": save_key}
        )
        assert response.status_code == 503
        saved = checked(client, "GET", f"{run_api}/revision-operations/{save_key}")
        assert (
            saved["lookup"] == "resolved" and saved["receipt"]["outcome"] == "created"
        )
        revisions = checked(client, "GET", f"{run_api}/revisions")["items"]
        assert (
            len(revisions) == 1
            and revisions[0]["id"] == saved["receipt"]["revision"]["id"]
        )
    trace = [
        json.loads(line)
        for line in (WORK / "operations.jsonl").read_text().splitlines()
    ]
    for operation, key, status in (
        ("draft", draft_key, 200),
        ("revision", save_key, 201),
    ):
        assert [
            (r["event"], r["upstream"], r["client"])
            for r in trace
            if r["operation"] == operation and r["keySha256"] == sha(key.encode())
        ] == [
            ("response_replaced_after_commit", status, 503),
            ("lookup", 200, 200),
        ]
    dump(
        "replay-result.json",
        {
            "draftReceipt": receipt["outcome"],
            "revisionReceipt": saved["receipt"]["outcome"],
            "formalVersionCount": len(revisions),
        },
    )
    print("Both committed writes recovered by their exact original operation keys")


def snapshot_digest():
    fixture = load("fixtures.json")["workspace"]
    api = f"/api/research-runs/{fixture['run']}"
    normalized = lambda x: sha(
        json.dumps(x, ensure_ascii=False, sort_keys=True).encode()
    )
    with http() as client:
        login(client)
        hashes = {
            "run": normalized(checked(client, "GET", api)),
            "history": normalized(checked(client, "GET", f"{api}/revisions")),
        }
        for index in (1, 2):
            revision, attempt = fixture[f"v{index}"], fixture[f"c{index}"]
            route = f"{api}/revisions/{revision}/report/attempts/{attempt}"
            for _ in range(50):
                snapshot = checked(client, "GET", route + "/snapshot")
                if snapshot["check"]["status"] == "completed":
                    break
                time.sleep(0.2)
            assert snapshot["check"]["status"] == "completed"
            selection = snapshot["selection"]
            assert (selection["revisionId"], selection["attemptId"]) == (
                revision,
                attempt,
            )
            hashes[f"v{index}-snapshot"] = normalized(snapshot)
            hashes[f"v{index}-image"] = sha(
                client.get(route + "/image").raise_for_status().content
            )
    dump(MODE + "-restart.json", hashes)
    if MODE == "after":
        assert hashes == load("before-restart.json")
        print("All six original readback hashes match after PostgreSQL and API restart")


def toggle_image():
    key = load("fixtures.json")["workspace"]["imageKey"]
    assert len(key) == 32 and set(key) <= set("0123456789abcdef")
    source = WORK / "images" / (key + ".png")
    destination = source.with_suffix(".supp-held")
    if MODE == "restore":
        source, destination = destination, source
    assert source.is_file() and not destination.exists()
    source.rename(destination)


if MODE == "seed":
    seed()
elif MODE == "replay":
    replay()
elif MODE in ("before", "after"):
    snapshot_digest()
elif MODE in ("hold", "restore"):
    toggle_image()
else:
    raise SystemExit("Unsupported verification step")
