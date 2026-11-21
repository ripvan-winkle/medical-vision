"""Compare the list API with the generated, independent fixture manifest."""

import io
import json
import os
import uuid
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text
from sqlalchemy.engine import make_url

from medical_vision_api import main, research
from medical_vision_api.config import Settings

PATH = "/api/image-records"
ORIGIN = {"Origin": "http://127.0.0.1:15173"}
SORTS = ("created_asc", "created_desc", "updated_asc", "updated_desc")


@pytest.fixture
def fixture(monkeypatch):
    directory = os.environ.get("VISION_V15_FIXTURE_DIR")
    if not directory:
        pytest.skip("requires isolated v15 fixture")
    url = os.environ["VISION_DATABASE_URL"]
    parsed = make_url(url)
    assert (parsed.host, parsed.port, parsed.database) == ("127.0.0.1", 15621, "vision_app")
    rows = json.loads((Path(directory) / "fixture.json").read_text())
    accounts = json.loads((Path(directory) / "accounts.json").read_text())
    monkeypatch.setattr(main, "recover_orphans", lambda engine: None)
    send = httpx.Client.send

    def local_send(client, request, **kwargs):
        assert request.url.host == "testserver"
        return send(client, request, **kwargs)

    def no_stage(*args, **kwargs):
        pytest.fail("list operation unexpectedly starts research")

    monkeypatch.setattr(httpx.Client, "send", local_send)
    monkeypatch.setattr(research, "run_stage", no_stage)
    app = main.create_app(Settings(url), run_check_worker=False)
    with TestClient(app, headers=ORIGIN) as client:
        yield client, rows, accounts, app.state.engine


def login(client, account):
    assert client.post("/api/auth/login", json={key:account[key] for key in ("username","password")}).status_code == 200


def listing(client, params):
    cursor, ids = "", []
    while cursor is not None:
        response = client.get(PATH, params={**params,"cursor":cursor})
        assert response.status_code == 200, response.text
        result = response.json()
        assert len(result["items"]) <= 20
        ids.extend(item["id"] for item in result["items"])
        cursor = result["next_cursor"]
    return ids, result


def expected(rows, mode, sort="created_desc", owner="a", **filters):
    field, direction = sort.split("_")
    selected = [row for row in rows if row["owner"]==owner and row["archived"]==(mode=="archived")
                and all(row[key]==value for key,value in filters.items())]
    return [row["id"] for row in sorted(selected,key=lambda row:(datetime.fromisoformat(row[field]),row["id"]),reverse=direction=="desc")]


def test_numbered_pages_keep_a_filtered_snapshot(fixture):
    client, rows, accounts, engine = fixture
    login(client, accounts["a"])
    params = {"page_size": 10, "source": "upload", "sort": "created_desc"}
    expected_ids = expected(rows, "active", source="upload")
    assert len(expected_ids) > 20
    response = client.get(PATH, params=params)
    assert response.status_code == 200, response.text
    first = response.json()
    assert first["matched_count"] == len(expected_ids)
    assert [item["id"] for item in first["items"]] == expected_ids[:10]
    snapshot = first["snapshot_cursor"]
    third = client.get(PATH, params={**params, "page": 3, "cursor": snapshot}).json()
    assert third["page"] == 3 and third["page_size"] == 10
    assert [item["id"] for item in third["items"]] == expected_ids[20:30]
    assert client.get(PATH, params={**params, "page_size": 20, "cursor": snapshot}).status_code == 400
    rid = expected_ids[0]
    with engine.begin() as conn:
        conn.execute(text("UPDATE vision_image_records SET archived=true WHERE id=:id"), {"id": rid})
    try:
        assert client.get(PATH, params={**params, "page": 2, "cursor": snapshot}).status_code == 409
    finally:
        with engine.begin() as conn:
            conn.execute(text("UPDATE vision_image_records SET archived=false WHERE id=:id"), {"id": rid})
    login(client, accounts["b"])
    assert client.get(PATH, params={**params, "page": 2, "cursor": snapshot}).status_code == 400


def test_all_sorts_modes_and_filters(fixture):
    client, rows, accounts, _ = fixture
    login(client, accounts["a"])
    for mode in ("active","archived"):
        for sort in SORTS:
            ids, result = listing(client, {"mode":mode,"sort":sort})
            assert ids==expected(rows,mode,sort) and len(ids)==60
            assert result["matched_count"]==60 and result["counts"]=={"active":60,"archived":60}
        cases = {
            "analysis": ("unrun","queued","running","succeeded","failed","interrupted"),
            "review": ("unsaved","unreviewed","partial","complete"),
            "source": ("sample","upload"),
        }
        for field, values in cases.items():
            for value in values:
                selection={field:value}
                ids,result=listing(client,{"mode":mode,**selection})
                assert ids==expected(rows,mode,**selection)
                assert result["matched_count"]==len(ids)
        selection={"analysis":"unrun","review":"unsaved","source":"upload"}
        ids,result=listing(client,{"mode":mode,**selection,"start":"2026-01-26",
                                   "from":"2026-01-26T00:00:00Z","zone":"UTC"})
        assert ids==expected(rows,mode,**selection) and result["matched_count"]==len(ids)>20


def test_dates_reject_conflicts_and_respect_utc_month_and_dst(fixture):
    client,rows,accounts,_=fixture
    login(client,accounts["a"])
    date_filter={"start":"2026-01-31","end":"2026-01-31","zone":"America/Los_Angeles",
                 "from":"2026-01-31T08:00:00Z","until":"2026-02-01T08:00:00Z"}
    changes=[
        {"start":"2026-03-08","end":"2026-03-08","from":"2026-03-08T08:00:00Z","until":"2026-03-09T07:00:00Z"},
        {"start":"2026-01-29","end":"2026-01-30","from":"2026-01-29T08:00:00Z","until":"2026-01-31T08:00:00Z"},
    ]
    for params in [date_filter,*[{**date_filter,**p} for p in changes]]:
        expected_ids={r["id"] for r in rows if r["owner"]=="a" and not r["archived"]
                      and datetime.fromisoformat(params["from"])<=datetime.fromisoformat(r["created"])<datetime.fromisoformat(params["until"])}
        ids,result=listing(client,{**params,"sort":"updated_asc"})
        assert set(ids)==expected_ids and result["matched_count"]==len(ids)
    for params in [
        {**date_filter,"start":"2026-01-32"}, {**date_filter,"until":"2026-01-30T08:00:00Z"},
        {**date_filter,"zone":"Unknown/Zone"}, {"zone":"UTC"}, {"analysis":"wrong"},
        {"sort":"wrong"}, {"page":1,"source":"sample"},
    ]:
        assert client.get(PATH,params=params).status_code==400
    assert client.get(PATH+"?source=upload&source=sample").status_code==400


def test_cursor_scope_and_visible_changes(fixture):
    client,_,accounts,engine=fixture
    login(client,accounts["a"])
    params={"analysis":"unrun","source":"upload"}
    first=client.get(PATH,params=params).json()
    cursor=first["next_cursor"]
    assert cursor
    for change in [{"mode":"archived"},{"analysis":"succeeded"},{"source":"sample"},{"sort":"created_asc"}]:
        assert client.get(PATH,params={**params,**change,"cursor":cursor}).status_code==400
    assert client.get(PATH,params={**params,"cursor":cursor+"0"}).status_code==400
    first_record=first["items"][0]
    rid=first_record["id"]
    body={"expected_version":first_record["metadata_version"],"display_name":"合成改名检查"}
    assert client.put(f"{PATH}/{rid}/organization",json=body).status_code==200
    assert client.get(PATH,params={**params,"cursor":cursor}).status_code==200
    with engine.begin() as conn:
        conn.execute(text("UPDATE vision_image_records SET archived=true WHERE id=:id"),{"id":rid})
    try:
        assert client.get(PATH,params={**params,"cursor":cursor}).status_code==409
        assert client.get(PATH,params=params).json()["matched_count"]==first["matched_count"]-1
    finally:
        with engine.begin() as conn:
            conn.execute(text("UPDATE vision_image_records SET archived=false WHERE id=:id"),{"id":rid})


def test_isolation_and_report_reads(fixture):
    client,rows,accounts,engine=fixture
    assert client.get(PATH,params={"source":"upload"}).status_code==401
    login(client,accounts["a"])
    a_id=client.get(PATH).json()["items"][0]["id"]
    token=client.get(PATH).json()["next_cursor"]
    run=accounts["a"]["runs"][0]
    revisions=accounts["a"]["revisions"]
    paths=[]
    for revision in revisions:
        base=f"/api/research-runs/{run}/revisions/{revision}"
        attempt=client.get(base+"/report/attempts").json()["items"][0]["id"]
        paths.extend([base,base+"/check",base+f"/report/attempts/{attempt}/snapshot"])
    before=[client.get(path).json() for path in paths]
    listing(client,{"analysis":"succeeded","sort":"updated_desc"})
    assert [client.get(path).json() for path in paths]==before
    login(client, accounts["a"])
    assert client.get(PATH, params={"cursor":token}).status_code==400
    for actor in ("b","admin"):
        login(client,accounts[actor])
        ids, result = listing(client, {"source":"upload"})
        assert ids==expected(rows,"active",owner=actor,source="upload")
        assert sum(result["counts"].values())==(7 if actor=="b" else 0)
        assert client.get(PATH,params={"cursor":token}).status_code==400
        assert client.get(f"{PATH}/{a_id}").status_code==404
        assert all(client.get(path).status_code==404 for path in paths)
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE vision_sessions SET expires_at=now()-interval '1 second'
            WHERE user_id=(SELECT id FROM vision_users WHERE username=:name)
        """), {"name":accounts["admin"]["username"]})
    assert client.get(PATH,params={"source":"upload"}).status_code==401


def test_membership_and_order_mutations_invalidate_cursor(fixture):
    client,_,accounts,engine=fixture
    login(client,accounts["a"])
    scope={"analysis":"unrun","review":"unsaved","source":"upload"}
    seed=client.get(PATH,params=scope).json()
    rid=seed["items"][0]["id"]
    with engine.begin() as conn:
        owner,inp=conn.execute(text("SELECT owner_id,input_id FROM vision_image_records WHERE id=:id"),{"id":rid}).one()
    params={"sort":"updated_asc"}
    old_sorted=client.get(PATH,params=params).json()["next_cursor"]
    with engine.begin() as conn:
        previous=conn.execute(text("SELECT updated_at FROM vision_image_records WHERE id=:id"),{"id":rid}).scalar_one()
        conn.execute(text("UPDATE vision_image_records SET updated_at='2000-01-01 UTC' WHERE id=:id"),{"id":rid})
    try:
        assert client.get(PATH,params={**params,"cursor":old_sorted}).status_code==409
    finally:
        with engine.begin() as conn:
            conn.execute(text("UPDATE vision_image_records SET updated_at=:previous WHERE id=:id"),{"id":rid,"previous":previous})

    with engine.begin() as conn:
        run=conn.execute(text("""
            INSERT INTO vision_research_runs(id,record_id,owner_id,status)
            VALUES(gen_random_uuid(),:id,:owner,'queued') RETURNING id
        """),{"id":rid,"owner":owner}).scalar_one()
    try:
        assert client.get(PATH,params={**scope,"cursor":seed["next_cursor"]}).status_code==409
        assert client.get(PATH,params=scope).json()["matched_count"]==seed["matched_count"]-1
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM vision_research_runs WHERE id=:id"),{"id":run})

    with engine.begin() as conn:
        copy=conn.execute(text("""
          INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key)
          SELECT gen_random_uuid(),owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,gen_random_uuid()::text
          FROM vision_image_inputs WHERE id=:id RETURNING id
        """),{"id":inp}).scalar_one()
        new=conn.execute(text("""
          INSERT INTO vision_image_records(id,owner_id,input_id)
          VALUES(gen_random_uuid(),:owner,:inp) RETURNING id
        """),{"owner":owner,"inp":copy}).scalar_one()
    try:
        assert client.get(PATH,params={**scope,"cursor":seed["next_cursor"]}).status_code==409
        assert client.get(PATH,params=scope).json()["matched_count"]==seed["matched_count"]+1
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM vision_image_records WHERE id=:id"),{"id":new})
            conn.execute(text("DELETE FROM vision_image_inputs WHERE id=:id"),{"id":copy})


def test_latest_saved_opinions_change_membership_but_draft_does_not(fixture):
    client,_,accounts,_=fixture
    login(client,accounts["a"])
    scope={"review":"unsaved"}
    initial=client.get(PATH,params=scope).json()
    run=accounts["a"]["runs"][1]
    path=f"/api/research-runs/{run}"
    draft=client.get(path+"/draft").json()
    head=client.get(path+"/revision-head").json()
    items={f"E{i}":{"text":None,"opinion":"认可","reason":""} for i in range(1,6)}
    def fresh():
        return {"Idempotency-Key":str(uuid.uuid4())}
    response=client.put(path+"/draft",headers=fresh(),json={"base":draft["base"],"expected_revision":0,
                        "base_revision_id":None,"items":items,"note":"仅草稿","summary":[]})
    assert response.status_code==200,response.text
    assert client.get(PATH,params={**scope,"cursor":initial["next_cursor"]}).status_code==200
    assert client.get(PATH,params=scope).json()["matched_count"]==initial["matched_count"]
    response=client.post(path+"/revisions",headers=fresh(),json={"base_revision_id":None,
                         "source_digest":head["source_digest"],"items":items,"note":"正式复核","summary":[]})
    assert response.status_code==201,response.text
    assert client.get(PATH,params={**scope,"cursor":initial["next_cursor"]}).status_code==409
    assert client.get(PATH,params=scope).json()["matched_count"]==initial["matched_count"]-1
    record=client.get(path).json()["record_id"]
    ids,_=listing(client,{"review":"complete"})
    assert record in ids


def test_local_image_input_and_recent_study_regression(fixture):
    client,_,accounts,_=fixture
    login(client,accounts["a"])
    assert client.get("/api/samples").status_code==200
    recent=client.get("/api/image-records-recent").json()["items"]
    assert len(recent)==5 and all(item["run_id"] for item in recent)
    for image_format in ("PNG","JPEG"):
        image=io.BytesIO()
        Image.new("RGB",(32,24),"orange").save(image,format=image_format)
        staged=client.post("/api/image-inputs",files={"file":(
            f"synthetic.{image_format.lower()}",image.getvalue(),f"image/{image_format.lower()}"
        )})
        assert staged.status_code==200,staged.text
        preview=client.get(f"/api/image-inputs/{staged.json()['id']}/image")
        assert preview.status_code==200 and preview.headers["content-type"]=="image/png"
