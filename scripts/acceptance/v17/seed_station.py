"""Seed a new 15642 station with two synthetic images and two accounts."""

import hashlib
import io
import json
import os
import secrets
import shutil
import uuid
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from seed_second_check import seed_alternate
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations

ROOT = Path(__file__).resolve().parents[3]
STATE = Path(os.environ.get("VISION_V17_FIXTURE_DIR", ROOT / "storage/v17-station"))
url = os.environ["VISION_DATABASE_URL"]
db = make_url(url)
if (db.host, db.port, db.database, db.username) != (
    "127.0.0.1",
    15641 if "VISION_V17_FIXTURE_DIR" in os.environ else 15642,
    "vision_app",
    "vision_app",
):
    raise SystemExit("dedicated v17 station required")
engine = create_engine(url)
accounts = {}
with engine.begin() as conn:
    if not conn.execute(
        text("SELECT to_regclass('public.vision_schema_version') IS NULL")
    ).scalar_one():
        raise SystemExit("refusing nonempty station")
    apply_migrations(conn, Path(os.environ.get("VISION_V17_FIXTURE_MIGRATIONS", ROOT / "apps/api/migrations")))
    for label in ("a", "b", "admin"):
        name = "v17_" + uuid.uuid4().hex[:12]
        password = secrets.token_urlsafe(24)
        conn.execute(
            text(
                "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)"
            ),
            {"id": uuid.uuid4(), "name": name, "role": "admin" if label == "admin" else "user", "password": hash_password(password)},
        )
        accounts[label] = {"username": name, "password": password, "runs": []}
images = []
for color in ("orange", "blue"):
    buf = io.BytesIO()
    Image.new("RGB", (32, 24), color).save(buf, "PNG")
    images.append(buf.getvalue())
os.environ.update(
    {
        "VISION_LOCAL_HTTP": "1",
        "VISION_TRUSTED_ORIGIN": "http://127.0.0.1:15173",
        "VISION_IMAGE_ROOT": str((STATE / "images").resolve()),
        "VISION_SAMPLE_MANIFEST": "",
        "VISION_V03_TEST_IMAGE_HASHES": ",".join(
            hashlib.sha256(x).hexdigest() for x in images
        ),
    }
)
(STATE / "image-hashes").write_text(os.environ["VISION_V03_TEST_IMAGE_HASHES"])
original = research.run_stage
second_scores = False


def fake_stage(name, row, prior, **kwargs):
    if name == "cv":
        assert prior["prepare"]["synthetic"] is True
        return {
            "scores": ([0.826, 0.1, None, 0.2, 0.4] if second_scores else [0.124857, 0.3, None, 0.7, 0.9]),
            "model": "synthetic-v17",
            "preprocessing": "synthetic-v17",
        }
    return original(name, row, prior, **kwargs)


research.run_stage = fake_stage
original_send = httpx.Client.send


def only_local(self, request, **kwargs):
    if request.url.host != "testserver":
        raise RuntimeError("external HTTP forbidden")
    return original_send(self, request, **kwargs)


httpx.Client.send = only_local
for label in ("a", "b"):
    account = accounts[label]
    with TestClient(
        create_app(Settings(url), run_check_worker=False),
        headers={"Origin": "http://127.0.0.1:15173"},
    ) as client:
        assert (
            client.post(
                "/api/auth/login",
                json={"username": account["username"], "password": account["password"]},
            ).status_code
            == 200
        )
        for image in ([images[i % 2] for i in range(7)] if label == "a" else images[1:]):
            r = client.post(
                "/api/image-inputs",
                files={"file": ("synthetic.png", image, "image/png")},
            )
            r.raise_for_status()
            r = client.post(
                f"/api/image-inputs/{r.json()['id']}/confirm", json={"confirmed": True}
            )
            r.raise_for_status()
            r = client.post(f"/api/image-records/{r.json()['id']}/run")
            r.raise_for_status()
            run = r.json()["id"]
            assert (
                client.get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
            )
            account["runs"].append(run)
        if label == "a":
            root = f"/api/research-runs/{account['runs'][0]}"
            q = client.post(root + "/followups", json={"base":"machine", "question":"E3 的分数及胸腔积液的概念是什么？"}, headers={"Idempotency-Key":str(uuid.uuid4())})
            assert q.status_code == 202
            turn = client.get(root + "/followups").json()["items"][-1]
            answer = client.post(root + "/summary-sources",json={"kind":"answer","base":"machine","turn_id":turn["id"]}).json()["source"]
            knowledge = client.post(root + "/summary-sources",json={"kind":"knowledge","base":"machine","turn_id":turn["id"],"reference":"K3"}).json()["source"]
            head = client.get(root + "/revision-head").json()
            body = {
                "base_revision_id": None,
                "source_digest": head["source_digest"],
                "items": {
                    f"E{i}": {"text": None, "opinion": "未复核", "reason": ""}
                    for i in range(1, 6)
                },
                "note": "合成版本一",
                "summary": [answer,knowledge],
            }
            r = client.post(
                root + "/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert r.status_code == 201
            first = r.json()["revision"]["id"]
            body.update({"base_revision_id": first, "note": "合成版本二", "summary": [knowledge]})
            r = client.post(
                root + "/revisions",
                json=body,
                headers={"Idempotency-Key": str(uuid.uuid4())},
            )
            assert r.status_code == 201
            account["revisions"] = [first, r.json()["revision"]["id"]]
            seed_alternate(engine, first)
            base_key = client.get(root + "/followups").json()["body_key"]
            legacy = {
                "text": "旧版合成回答：该分数未经校准。",
                "references": ["E1"],
                "focus": "E1",
            }
            with engine.begin() as conn:
                owner = conn.execute(
                    text("SELECT owner_id FROM vision_research_runs WHERE id=:id"),
                    {"id": uuid.UUID(account["runs"][0])},
                ).scalar_one()
                conn.execute(
                    text(
                        "INSERT INTO vision_followup_turns(id,owner_id,run_id,body_key,operation_id,question,fingerprint,status,answer,focus) VALUES(:id,:owner,:run,:key,:op,'旧版合成问题','legacy-v11-frozen','succeeded',CAST(:answer AS jsonb),'E1')"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "owner": owner,
                        "run": uuid.UUID(account["runs"][0]),
                        "key": base_key,
                        "op": uuid.uuid4(),
                        "answer": json.dumps(legacy, ensure_ascii=False),
                    },
                )
        if label == "a":
            original_run=account["runs"][0]
            record=client.get(f"/api/research-runs/{original_run}").json()["record_id"]
            second_scores=True
            reply=client.post(f"/api/image-records/{record}/runs",
                json={"expected_run_id":original_run},headers={"Idempotency-Key":str(uuid.uuid4())})
            reply.raise_for_status()
            second=reply.json()["id"]
            second_scores=False
            account["multi_record"]=record
            account["second_run"]=second
            root=f"/api/research-runs/{second}"
            assert client.get(root).json()["status"]=="succeeded"
            turn=client.post(root+"/followups",json={"base":"machine","question":"E1 来源是什么？"},
                             headers={"Idempotency-Key":str(uuid.uuid4())})
            assert turn.status_code==202,turn.text
            source=client.post(root+"/summary-sources",json={"kind":"answer","base":"machine","turn_id":turn.json()["id"]})
            source.raise_for_status()
            head=client.get(root+"/revision-head").json()
            payload={"base_revision_id":None,"source_digest":head["source_digest"],
                     "items":{f"E{i}":{"text":None,"opinion":"未复核","reason":""} for i in range(1,6)},
                     "note":"第二次分析记录一","summary":[source.json()["source"]]}
            revisions=[]
            for index in range(2):
                payload["note"]=f"第二次分析 · 合成版本 {index+1}"
                if not os.environ.get("VISION_V17_LEGACY_FIXTURE"):
                    payload["items"]["E1"]={"text":"第一版的合成正文。" if index==0 else "第二版的合成正文。",
                        "opinion":"存疑" if index==0 else "不同意","reason":"两个正式版本的合成理由不同。"}
                    if index==1:
                        payload["summary"]=[]
                saved=client.post(root+"/revisions",json=payload,headers={"Idempotency-Key":str(uuid.uuid4())})
                assert saved.status_code==201,saved.text
                payload["base_revision_id"]=saved.json()["revision"]["id"]
                revisions.append(payload["base_revision_id"])
            account["second_revisions"]=revisions
# Add deterministic distributions without starting research.
fixture = []
with engine.begin() as conn:
    for label, extra in (("a", 113), ("b", 6)):
        owner = conn.execute(text("SELECT id FROM vision_users WHERE username=:name"),
                             {"name":accounts[label]["username"]}).scalar_one()
        first = conn.execute(text("""
            SELECT i.* FROM vision_image_inputs i JOIN vision_image_records r ON r.input_id=i.id
            WHERE r.owner_id=:owner ORDER BY r.created_at LIMIT 1
        """), {"owner":owner}).mappings().one()
        if label == "a":
            conn.execute(text("UPDATE vision_image_records SET archived=true WHERE id=(SELECT record_id FROM vision_research_runs WHERE id=:run)"), {"run":uuid.UUID(accounts["a"]["runs"][-1])})
        for row in conn.execute(text("""
            SELECT r.id,r.archived,r.created_at,GREATEST(r.updated_at,run.updated_at,rev.saved_at) AS updated_at,run.id AS run_id
            FROM vision_image_records r JOIN LATERAL (SELECT * FROM vision_research_runs WHERE record_id=r.id ORDER BY run_number DESC LIMIT 1) run ON true
            LEFT JOIN LATERAL (SELECT saved_at FROM vision_revisions WHERE run_id=run.id ORDER BY number DESC LIMIT 1) rev ON true
            WHERE r.owner_id=:owner
        """), {"owner":owner}).mappings():
            fixture.append({"id":str(row["id"]),"owner":label,"archived":row["archived"],
                            "analysis":"succeeded","source":"upload",
                            "review":("unreviewed" if os.environ.get("VISION_V17_LEGACY_FIXTURE") else "partial")
                                if label == "a" and str(row["run_id"]) == accounts["a"]["second_run"] else "unsaved",
                            "created":row["created_at"].isoformat(),"updated":row["updated_at"].isoformat()})
        for n in range(extra):
            inp, rid, storage = uuid.uuid4(), uuid.uuid4(), uuid.uuid4().hex
            shutil.copyfile(STATE / "images" / (first["storage_key"] + ".png"), STATE / "images" / (storage + ".png"))
            archived = n >= 54 if label == "a" else n >= 3
            status = ("queued", "running", "succeeded", "failed", "interrupted")[n % 5] if n % 12 < 6 else None
            source = "sample" if n % 12 < 2 else "upload"
            if n % 12 >= 6:
                source = "upload"
            created = f"2026-01-{n % 4 + 27:02}T00:00:00Z"
            updated = f"2026-02-{n % 3 + 1:02}T00:00:00Z"
            conn.execute(text("""
                INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key)
                VALUES(:id,:owner,:kind,:label,:view,:ih,:sh,:w,:h,:size,:storage)
            """), {"id":inp,"owner":owner,"kind":source,"label":f"合成影像 {n+1}","view":first["view_evidence"],"ih":first["input_sha256"],"sh":first["saved_sha256"],"w":first["width"],"h":first["height"],"size":first["bytes"],"storage":storage})
            conn.execute(text("""
                INSERT INTO vision_image_records(id,owner_id,input_id,archived,created_at,updated_at,display_name)
                VALUES(:id,:owner,:input,:archived,:created,:updated,:name)
            """), {"id":rid,"owner":owner,"input":inp,"archived":archived,"created":created,"updated":updated,
                  "name":"长名称合成影像" * 10 if n == 10 else None})
            review = "unsaved"
            if status:
                run = uuid.uuid4()
                conn.execute(text("""
                    INSERT INTO vision_research_runs(id,record_id,owner_id,status,created_at,updated_at)
                    VALUES(:run,:id,:owner,:status,:created,:updated)
                """), {"run":run,"id":rid,"owner":owner,"status":status,"created":created,"updated":updated})
                if status == "succeeded" and n % 3 != 0:
                    review = "partial" if n % 3 == 1 else "complete"
                    opinions = ["认可","存疑","不同意","认可","存疑"] if review == "complete" else ["存疑","未复核","未知"]
                    content = {"items":{f"E{i}":{"opinion":value} for i,value in enumerate(opinions,1)}}
                    conn.execute(text("""
                        INSERT INTO vision_revisions(id,run_id,record_id,owner_id,number,source_digest,content_digest,normalization_version,content,source_snapshot,saved_at)
                        VALUES(:rev,:run,:id,:owner,1,'synthetic','synthetic','nfc-lf-v1',CAST(:content AS jsonb),'{}',:updated)
                    """), {"rev":uuid.uuid4(),"run":run,"id":rid,"owner":owner,"content":json.dumps(content),"updated":updated})
            fixture.append({"id":str(rid),"owner":label,"archived":archived,"analysis":status or "unrun",
                            "source":source,"review":review,"created":created,"updated":updated})
(STATE / "fixture.json").write_text(json.dumps(fixture, ensure_ascii=False, indent=2))
fd = os.open(STATE / "accounts.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as out:
    json.dump(accounts, out)
engine.dispose()
print(
    "Synthetic station prepared: A has 60 active and 60 archived; B and admin isolated; no external request"
)
