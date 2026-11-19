"""Multi-run acceptance with a disposable PostgreSQL and synthetic execution."""
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from medical_vision_api import main, research
from medical_vision_api.config import Settings

ORIGIN = {"Origin":"http://127.0.0.1:15173"}
RECORDS = "/api/image-records"
RUNS = "/api/research-runs"


@pytest.fixture
def fixture(monkeypatch):
    raw=os.environ.get("VISION_V16_FIXTURE_DIR")
    if not raw:
        pytest.skip("requires dedicated synthetic PostgreSQL")
    directory=Path(raw)
    url=os.environ["VISION_DATABASE_URL"]
    parsed=make_url(url)
    assert (parsed.host,parsed.port,parsed.database)==("127.0.0.1",15631,"vision_app")
    accounts=json.loads((directory/"accounts.json").read_text())
    hashes=(directory/"image-hashes").read_text()
    monkeypatch.setenv("VISION_V03_TEST_IMAGE_HASHES",hashes)
    monkeypatch.setattr(main,"recover_orphans",lambda _engine:None)
    original=research.run_stage
    send=httpx.Client.send
    def local_only(client,request,**kwargs):
        assert request.url.host=="testserver"
        return send(client,request,**kwargs)
    def stages(name,row,prior,**kwargs):
        if name=="cv":
            assert prior["prepare"]["synthetic"] is True
            return {"scores":[0.64,0.2,None,0.4,0.7],"model":"synthetic-v16","preprocessing":"synthetic-v16"}
        return original(name,row,prior,**kwargs)
    monkeypatch.setattr(httpx.Client,"send",local_only)
    monkeypatch.setattr(research,"run_stage",stages)
    app=main.create_app(Settings(url),run_check_worker=False)
    with TestClient(app,headers=ORIGIN) as a:
        yield a,accounts,app,app.state.engine


def login(client,account):
    assert client.post("/api/auth/login",json={k:account[k] for k in ("username","password")}).status_code==200


def post(client,path,base,key=None,**extra):
    return client.post(path,json={"expected_run_id":base,**extra},headers={"Idempotency-Key": key or str(uuid.uuid4())})


def from_run(client,run):
    result=client.get(f"{RUNS}/{run}")
    assert result.status_code==200,result.text
    return result.json()


def test_dual_sessions_duplicate_receipt_and_explicit_third_run(fixture):
    a,accounts,app,engine=fixture
    account=accounts["a"]
    login(a,account)
    selected=account["runs"][1]
    record=from_run(a,selected)["record_id"]
    path=f"{RECORDS}/{record}/runs"
    b=TestClient(app,headers=ORIGIN)
    login(b,account)
    assert a.cookies!=b.cookies
    key=str(uuid.uuid4())
    race=Barrier(2)
    def concurrent(client,k):
        race.wait(timeout=5)
        return post(client,path,selected,k)
    other_key=str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(concurrent,a,key)
        second=pool.submit(concurrent,b,other_key)
        responses=(first.result(),second.result())
    assert sorted(r.status_code for r in responses)==[200,409]
    winner=next(i for i,r in enumerate(responses) if r.status_code==200)
    winning_key=(key,other_key)[winner]
    receipt=responses[winner].json()
    assert receipt["run_number"]==2
    assert post(b,path,selected,winning_key).json()==receipt
    assert post(b,path,receipt["id"],winning_key).status_code==409
    assert a.get(path+"/operations/"+winning_key).json()=={"lookup":"resolved",**receipt}
    assert a.get(path+"/operations/"+str(uuid.uuid4())).json()=={"lookup":"missing"}
    assert a.post(f"{RECORDS}/{record}/run").json()["id"]==receipt["id"]
    assert from_run(a,receipt["id"])["status"]=="succeeded"
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_research_attempts WHERE run_id=:id"),{"id":receipt["id"]}).scalar_one()==5
        assert conn.execute(text("SELECT count(*) FROM vision_reanalysis_operations WHERE record_id=:id"),{"id":record}).scalar_one()==1
    third=post(a,path,receipt["id"])
    assert third.status_code==200 and third.json()["run_number"]==3
    assert [r["run_number"] for r in a.get(path).json()["items"]]==[3,2,1]
    assert from_run(a,selected)["status"]=="succeeded"
    b.close()


def test_two_groups_report_evidence_and_cross_run_boundaries(fixture):
    a,accounts,_,_=fixture
    login(a,accounts["a"])
    account=accounts["a"]
    first,second=account["runs"][0],account["second_run"]
    group=a.get(f"{RECORDS}/{account['multi_record']}/runs").json()
    assert group["current_id"]==second
    assert [(r["id"],r["run_number"],r["version_count"]) for r in group["items"]]==[(second,2,2),(first,1,2)]
    old,new=from_run(a,first),from_run(a,second)
    assert old["evidence"]["input_sha256"]==new["evidence"]["input_sha256"]
    old_scores=[i["score"] for i in old["evidence"]["items"]]
    new_scores=[i["score"] for i in new["evidence"]["items"]]
    assert old_scores!=new_scores and old_scores[2] is None and new_scores[2] is None
    turns=[a.get(f"{RUNS}/{run}/followups").json()["items"] for run in (first,second)]
    assert turns[0][0]["id"]!=turns[1][0]["id"]
    assert a.post(f"{RUNS}/{second}/summary-sources",json={"kind":"answer","base":"machine","turn_id":turns[0][0]["id"]}).status_code in (404,409,422)
    for run,other,versions in [(first,second,account["revisions"]),(second,first,account["second_revisions"])]:
        for number,revision in enumerate(versions,1):
            version=f"/revisions/{revision}"
            base=f"{RUNS}/{run}{version}"
            detail=a.get(base)
            assert detail.status_code==200 and detail.json()["revision"]["number"]==number
            assert detail.json()["content"]["summary"]
            attempts=a.get(base+"/report/attempts").json()["items"]
            assert len(attempts)==(2 if run==first and number==1 else 1)
            for attempt in attempts:
                suffix=f"{version}/report/attempts/{attempt['id']}/snapshot"
                report=a.get(f"{RUNS}/{run}{suffix}")
                assert report.status_code==200 and report.json()["revision"]["id"]==revision
                assert a.get(f"{RUNS}/{other}{suffix}").status_code==404
            assert a.get(f"{RUNS}/{other}{version}/check").status_code==404
    snapshots={}
    for run in (first,second):
        route=f"{RUNS}/{run}"
        base=a.get(route+"/draft").json()
        latest=a.get(route+"/revision-head").json()["latest"]["id"]
        payload={"base":base["base"],"expected_revision":0,"base_revision_id":latest,
                 "items":{f"E{i}":{"text":None,"opinion":"未复核","reason":""} for i in range(1,6)},
                 "note":f"独立草稿 {run}","summary":[]}
        response=a.put(route+"/draft",json=payload,headers={"Idempotency-Key":str(uuid.uuid4())})
        snapshots[run]=a.get(route+"/draft").json()
        if run == first:
            assert base["is_current_run"] is False
            assert response.status_code == 409 and response.json()["outcome"] == "conflict"
            assert snapshots[run] == base
        else:
            assert base["is_current_run"] is True
            assert response.status_code == 200, response.text
            assert snapshots[run]["draft"]["content"]["note"] == payload["note"]
    second_draft=snapshots[second]["draft"]
    assert a.post(f"{RUNS}/{second}/draft/discard",json={
        "base":second_draft["base_token"],"base_revision_id":second_draft["base_revision_id"],
        "expected_revision":second_draft["revision"],
    }).status_code==200
    assert a.get(f"{RUNS}/{first}/draft").json() == snapshots[first]
    for who in ("b","admin"):
        login(a,accounts[who])
        assert a.get(f"{RECORDS}/{account['multi_record']}/runs").status_code==404
        assert post(a,f"{RECORDS}/{account['multi_record']}/runs",second).status_code==404
        assert a.get(f"{RUNS}/{first}/revisions/{account['revisions'][0]}").status_code==404


def test_saved_and_discarded_draft_preconditions(fixture):
    a,accounts,_,_=fixture
    account=accounts["a"];login(a,account)
    run=account["runs"][2]
    record=from_run(a,run)["record_id"]
    base=f"{RUNS}/{run}"
    path=f"{RECORDS}/{record}/runs"
    draft=a.get(base+"/draft").json()
    items={f"E{i}":{"text":None,"opinion":"认可","reason":""} for i in range(1,6)}
    payload={"base":draft["base"],"expected_revision":0,"base_revision_id":None,
             "items":items,"note":"持久草稿仅属于原运行","summary":[]}
    write=a.put(base+"/draft",json=payload,headers={"Idempotency-Key":str(uuid.uuid4())})
    assert write.status_code==200,write.text
    rev=write.json()["revision"]
    assert post(a,path,run).status_code==409
    key=str(uuid.uuid4())
    discard={"base":draft["base"],"base_revision_id":None,"expected_revision":rev}
    assert a.post(base+"/draft/discard",json=discard,headers={"Idempotency-Key":key}).status_code==200
    assert a.get(base+"/draft-operations/"+key).json()=={"outcome":"applied","revision":rev}
    assert a.post(base+"/draft/discard",json=discard,headers={"Idempotency-Key":key}).status_code==200
    second=post(a,path,run)
    assert second.status_code==200
    assert a.get(base+"/draft").json()["draft"] is None
    assert a.get(f"{RUNS}/{second.json()['id']}/draft").json()["draft"] is None

    current=second.json()["id"]; base=f"{RUNS}/{current}"
    orig=a.get(base+"/draft").json()
    payload.update(base=orig["base"])
    formal_body={"base_revision_id":None,"source_digest":orig["base"],"items":items,
                 "note":payload["note"],"summary":[]}
    stale_key=str(uuid.uuid4())
    formal=a.post(base+"/revisions",json={**formal_body,"reanalyze_unused":True},
                  headers={"Idempotency-Key":stale_key})
    assert formal.status_code==422
    pre_draft=a.post(base+"/revisions",json={**formal_body,"reanalysis_draft_revision":0},
                    headers={"Idempotency-Key":stale_key})
    assert pre_draft.status_code==201,pre_draft.text
    stale_head=pre_draft.json()["revision"]["id"]
    payload.update(note="新草稿未保存",base_revision_id=stale_head)
    draft_write=a.put(base+"/draft",json=payload,headers={"Idempotency-Key":str(uuid.uuid4())})
    assert draft_write.status_code==200,draft_write.text
    assert post(a,path,current,draft_revision=draft_write.json()["revision"],saved=True,saved_revision_id=stale_head).status_code==422
    assert post(a,path,current,save_operation_id=stale_key).status_code==409
    fresh_key=str(uuid.uuid4())
    fresh=a.post(base+"/revisions",json={**formal_body,"base_revision_id":stale_head,
                 "note":"继续编辑后保存","reanalysis_draft_revision":draft_write.json()["revision"]},
                 headers={"Idempotency-Key":fresh_key})
    assert fresh.status_code==201,fresh.text
    identical_key=str(uuid.uuid4())
    unchanged=a.post(base+"/revisions",json={**formal_body,"base_revision_id":fresh.json()["revision"]["id"],
                     "note":"继续编辑后保存","reanalysis_draft_revision":draft_write.json()["revision"]},
                     headers={"Idempotency-Key":identical_key})
    assert unchanged.status_code==200 and unchanged.json()["outcome"]=="unchanged",unchanged.text
    saved=post(a,path,current,save_operation_id=identical_key)
    assert saved.status_code==200 and saved.json()["run_number"]==3


def test_current_projection_and_archived_reanalysis(fixture):
    a,accounts,_,_=fixture
    account=accounts["a"];login(a,account)
    rid=account["multi_record"];run=account["second_run"]
    detail=a.get(f"{RECORDS}/{rid}").json()
    assert detail["run_id"]==run
    assert sum(row["id"]==rid for row in a.get(RECORDS+"-recent").json()["items"])==1
    mode_pages=[]
    cursor=""
    while cursor is not None:
        response=a.get(RECORDS,params={"cursor":cursor})
        assert response.status_code==200
        data=response.json();mode_pages.extend(data["items"]);cursor=data["next_cursor"]
    assert len(mode_pages)==len({r["id"] for r in mode_pages})==60
    row=next(r for r in mode_pages if r["id"]==rid)
    assert row["run_id"]==run and row["latest_revision"]["id"]==account["second_revisions"][-1]
    org=a.put(f"{RECORDS}/{rid}/organization",json={"expected_version":detail["metadata_version"],"archived":True})
    assert org.status_code==200
    next_run=post(a,f"{RECORDS}/{rid}/runs",run)
    assert next_run.status_code==200
    detail=a.get(f"{RECORDS}/{rid}").json()
    assert detail["archived"] and detail["run_id"]==next_run.json()["id"]
    assert from_run(a,run)["status"]=="succeeded"
    restore=a.put(f"{RECORDS}/{rid}/organization",json={"expected_version":detail["metadata_version"],"archived":False})
    assert restore.status_code==200


def test_failure_retry_and_orphan_recovery_preserve_the_old_run(fixture,monkeypatch):
    a,accounts,_,engine=fixture
    account=accounts["a"];login(a,account)
    old=account["runs"][3]
    old_snapshot=from_run(a,old)
    rid=old_snapshot["record_id"]
    original=research.run_stage
    failed={"once":False}
    def fail_cv(name,row,prior,**kwargs):
        if name=="cv" and not failed["once"]:
            failed["once"]=True
            raise research.StageFailure("synthetic_failure")
        return original(name,row,prior,**kwargs)
    monkeypatch.setattr(research,"run_stage",fail_cv)
    result=post(a,f"{RECORDS}/{rid}/runs",old)
    assert result.status_code==200
    new=result.json()["id"]
    assert from_run(a,new)["status"]=="failed"
    assert a.get(f"{RECORDS}/{rid}/run").json()["id"]==new
    assert from_run(a,old)==old_snapshot
    with engine.begin() as conn:
        conn.execute(text("UPDATE vision_research_runs SET status='queued' WHERE id=:id"),{"id":new})
    assert post(a,f"{RECORDS}/{rid}/runs",new).status_code==409
    research.recover_run(engine,uuid.UUID(new),include_queued=True)
    assert from_run(a,new)["status"]=="interrupted"
    retry=f"{RUNS}/{new}/retry"
    key={"Idempotency-Key":str(uuid.uuid4())}
    assert a.post(retry,headers=key).status_code==200
    assert a.post(retry,headers=key).status_code==200
    assert from_run(a,new)["status"]=="succeeded" and from_run(a,old)==old_snapshot
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM vision_research_attempts WHERE run_id=:id"),{"id":new}).scalar_one()==6
