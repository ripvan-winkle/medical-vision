"""Offline follow-ups: dedicated disposable PG and synthetic images only."""

import hashlib
import io
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.followup_rules import answer_question
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations
from medical_vision_api.run_contract import evidence_items

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = {"Origin": "http://127.0.0.1:15173"}
SCORES = [0.124857, 0.3, None, 0.7, 0.9]


def test_local_boundary_and_focus():
    evidence = evidence_items(SCORES)
    first = answer_question("E1 来源是什么", evidence, None, "synthetic")
    assert first["references"] == ["E1"] and "0.124857" in first["text"]
    second = answer_question(
        "这个分数意味着什么", evidence, first["focus"], "synthetic"
    )
    assert second["focus"] == "E1" and "未经校准" in second["text"]
    assert (
        "超出" in answer_question("E1 可以确诊吗", evidence, None, "synthetic")["text"]
    )
    assert (
        "超出" in answer_question("肺不张如何治疗", evidence, None, "synthetic")["text"]
    )
    assert (
        answer_question("E99 是什么", evidence, "E1", "synthetic")["references"] == []
    )
    assert "缺失" in answer_question("E3 分数", evidence, None, "synthetic")["text"]
    assert "侧别" in answer_question("侧别是什么", evidence, "E1", "synthetic")["text"]


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    url = os.environ.get("VISION_V14_TEST_URL")
    if not url:
        pytest.skip("requires isolated synthetic PG")
    db = make_url(url)
    assert (db.host, db.port, db.database) == ("127.0.0.1", 15611, "vision_v14_mock")
    engine = create_engine(url)
    with engine.begin() as conn:
        assert (
            conn.execute(text("SELECT marker FROM vision_v14_mock_marker")).scalar_one()
            == os.environ["VISION_V14_TEST_MARKER"]
        )
        apply_migrations(conn, ROOT / "apps/api/migrations")
        names = ["v11_" + uuid.uuid4().hex[:12] for _ in range(2)]
        for name in names:
            conn.execute(
                text(
                    "INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"
                ),
                {
                    "id": uuid.uuid4(),
                    "name": name,
                    "password": hash_password("synthetic-password"),
                },
            )
    images = []
    for color in ("orange", "blue"):
        buf = io.BytesIO()
        Image.new("RGB", (32, 24), color).save(buf, "PNG")
        images.append(buf.getvalue())
    monkeypatch.setenv("VISION_IMAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("VISION_SAMPLE_MANIFEST", "")
    monkeypatch.setenv(
        "VISION_V03_TEST_IMAGE_HASHES",
        ",".join(hashlib.sha256(image).hexdigest() for image in images),
    )
    monkeypatch.delenv("VISION_V03_TEST_FAIL_STAGE", raising=False)
    original = research.run_stage

    def fake_stage(name, row, prior, **kwargs):
        if name == "cv":
            assert prior["prepare"]["synthetic"] is True
            return {
                "scores": SCORES,
                "model": "synthetic-v11",
                "preprocessing": "synthetic-v11",
            }
        return original(name, row, prior, **kwargs)

    monkeypatch.setattr(research, "run_stage", fake_stage)
    original_send = httpx.Client.send

    def no_network(self, request, **kwargs):
        if request.url.host != "testserver":
            raise RuntimeError("external HTTP forbidden")
        return original_send(self, request, **kwargs)

    monkeypatch.setattr(httpx.Client, "send", no_network)
    app = create_app(Settings(url), run_check_worker=False)
    with (
        TestClient(app, headers=ORIGIN) as a,
        TestClient(
            create_app(Settings(url), run_check_worker=False), headers=ORIGIN
        ) as b,
    ):
        for client, name in ((a, names[0]), (b, names[1])):
            assert (
                client.post(
                    "/api/auth/login",
                    json={"username": name, "password": "synthetic-password"},
                ).status_code
                == 200
            )

        def create_run(client, image):
            r = client.post(
                "/api/image-inputs",
                files={"file": ("synthetic.png", image, "image/png")},
            )
            assert r.status_code == 200
            r = client.post(
                f"/api/image-inputs/{r.json()['id']}/confirm", json={"confirmed": True}
            )
            assert r.status_code == 200
            r = client.post(f"/api/image-records/{r.json()['id']}/run")
            assert r.status_code == 200
            run = r.json()["id"]
            assert (
                client.get(f"/api/research-runs/{run}").json()["status"] == "succeeded"
            )
            return run

        runs = [
            create_run(a, images[0]),
            create_run(a, images[1]),
            create_run(b, images[1]),
        ]
        yield {"a": a, "b": b, "engine": engine, "runs": runs, "app": app}
    engine.dispose()


def send(client, root, q, base="machine", key=None):
    return client.post(
        root + "/followups",
        json={"base": base, "question": q},
        headers={"Idempotency-Key": key or str(uuid.uuid4())},
    )




def test_record_organization_cas_and_privacy(ctx):
    a,b=ctx['a'],ctx['b']; run=ctx['runs'][0]
    with ctx['engine'].connect() as conn:
        rid=str(conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(run)}).scalar_one())
    path=f'/api/image-records/{rid}'
    original=a.get(path).json()
    assert original['display_name']==original['source_label'] and not original['archived'] and original['metadata_version']==0
    def put(client,body): return client.put(path+'/organization',json=body)
    for name in ('', ' \t ', 'a\nb', 'x'*81, '🩺'*81, 'ab\u0000'):
        assert put(a,{'expected_version':0,'display_name':name}).status_code==422
    good=put(a,{'expected_version':0,'display_name':'  🩺影像  '})
    assert good.status_code==200, good.text
    assert good.json()['display_name']=='🩺影像' and good.json()['metadata_version']==1
    same=put(a,{'expected_version':1,'display_name':'🩺影像'})
    assert same.json()['outcome']=='unchanged' and same.json()['updated_at']==good.json()['updated_at']
    assert put(a,{'expected_version':0,'archived':True}).status_code==409
    assert b.get(path).status_code==404 and put(b,{'expected_version':1,'archived':True}).status_code==404
    assert put(a,{'expected_version':1,'archived':True}).json()['archived'] is True
    assert put(a,{'expected_version':2,'archived':True}).json()['outcome']=='unchanged'
    assert not a.get('/api/image-records-recent').json()['items'] or all(x['id']!=rid for x in a.get('/api/image-records-recent').json()['items'])
    assert a.get(path).json()['source_label']==original['source_label']
    assert put(a,{'expected_version':2,'archived':False}).json()['archived'] is False
    assert put(a,{'expected_version':3,'display_name':'🩺'*80}).status_code==200


def test_cursor_mode_counts_and_recent(ctx):
    a=ctx['a'];engine=ctx['engine']
    with engine.begin() as conn:
        owner=conn.execute(text('SELECT owner_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(ctx['runs'][0])}).scalar_one()
        original=conn.execute(text('SELECT i.* FROM vision_image_inputs i WHERE i.owner_id=:owner LIMIT 1'),{'owner':owner}).mappings().one()
        for n in range(44):
            inp=uuid.uuid4()
            conn.execute(text('INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,:kind,:label,:view,:ih,:sh,:w,:h,:bytes,:storage)'),{'id':inp,'owner':owner,'kind':original['source_kind'],'label':original['source_label'],'view':original['view_evidence'],'ih':original['input_sha256'],'sh':original['saved_sha256'],'w':original['width'],'h':original['height'],'bytes':original['bytes'],'storage':uuid.uuid4().hex})
            conn.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id,archived) VALUES(:id,:owner,:input,:archived)'),{'id':uuid.uuid4(),'owner':owner,'input':inp,'archived':n>=22})
    active=a.get('/api/image-records',params={'cursor':'','mode':'active'}).json()
    archived=a.get('/api/image-records',params={'cursor':'','mode':'archived'}).json()
    assert active['counts']=={'active':24,'archived':22}
    for mode,first in [('active',active),('archived',archived)]:
        second=a.get('/api/image-records',params={'cursor':first['next_cursor'],'mode':mode}).json()
        assert len(first['items'])==20 and len(second['items'])==first['counts'][mode]-20
        assert not {x['id'] for x in first['items']} & {x['id'] for x in second['items']}
    assert a.get('/api/image-records',params={'cursor':active['next_cursor'],'mode':'archived'}).status_code==400
    recent=a.get('/api/image-records-recent').json()['items']
    assert len(recent)==2 and all(x['run_id'] in ctx['runs'] for x in recent)


def test_organization_does_not_change_formal_or_draft_snapshots(ctx):
    a=ctx['a'];engine=ctx['engine'];run=ctx['runs'][0];root=f'/api/research-runs/{run}'
    with engine.connect() as conn:
        rid=str(conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(run)}).scalar_one())
    turn=send(a,root,'E3 的分数及胸腔积液的概念是什么？');assert turn.status_code==202
    t=a.get(root+'/followups').json()['items'][-1]
    source=a.post(root+'/summary-sources',json={'kind':'answer','base':'machine','turn_id':t['id']}).json()['source']
    head=a.get(root+'/revision-head').json();items={f'E{i}':{'text':None,'opinion':'未复核','reason':''} for i in range(1,6)}
    body={'base_revision_id':None,'source_digest':head['source_digest'],'items':items,'note':'合成快照','summary':[source]}
    one=a.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())});assert one.status_code==201
    rev=one.json()['revision']['id'];attempt=a.get(root+f'/revisions/{rev}/report/attempts').json()['items'][0]['id']
    report=root+f'/revisions/{rev}/report/attempts/{attempt}/snapshot';before=a.get(report).json()
    evidence=a.get(root).json()['evidence'];turns=a.get(root+'/followups').json();draft=a.get(root+'/draft').json()
    draft_body={'base':draft['base'],'expected_revision':0,'base_revision_id':None,'items':items,'note':'未完成复核','summary':[source]}
    assert a.put(root+'/draft',json=draft_body,headers={'Idempotency-Key':str(uuid.uuid4())}).status_code==200
    draft_before=a.get(root+'/draft').json()
    path=f'/api/image-records/{rid}/organization'
    for version,fields in enumerate([{'display_name':'合成改名'},{'archived':True},{'archived':False}]):
        r=a.put(path,json={'expected_version':version,**fields});assert r.status_code==200,r.text
        assert a.get(report).json()==before and a.get(root).json()['evidence']==evidence and a.get(root+'/followups').json()==turns and a.get(root+'/draft').json()==draft_before
    assert before['revision']['content']['summary'][0]['evidence'][0]['score'] is None


def test_concurrent_target_updates_and_transaction_rollback(ctx):
    a=ctx['a'];run=ctx['runs'][0];engine=ctx['engine']
    with engine.connect() as conn: rid=str(conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(run)}).scalar_one())
    path=f'/api/image-records/{rid}/organization'
    def send_name(name):return a.put(path,json={'expected_version':0,'display_name':name})
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(send_name,['并发甲','并发乙']))
    assert sorted(x.status_code for x in responses)==[200,409]
    before=a.get(f'/api/image-records/{rid}').json()
    with engine.begin() as conn:
        conn.execute(text("CREATE FUNCTION v14_fail_update() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic failure'; END $$"))
        conn.execute(text('CREATE TRIGGER v14_fail_update BEFORE UPDATE ON vision_image_records FOR EACH ROW EXECUTE FUNCTION v14_fail_update()'))
    try:
        fail=a.put(path,json={'expected_version':1,'display_name':'应回滚','archived':True});assert fail.status_code==503
        after=a.get(f'/api/image-records/{rid}').json()
        assert (before['display_name'],before['archived'],before['metadata_version'],before['updated_at'])==(after['display_name'],after['archived'],after['metadata_version'],after['updated_at'])
    finally:
        with engine.begin() as conn:
            conn.execute(text('DROP TRIGGER v14_fail_update ON vision_image_records'))
            conn.execute(text('DROP FUNCTION v14_fail_update()'))


def test_admin_without_ownership_and_anonymous_are_denied(ctx):
    a=ctx['a'];engine=ctx['engine']
    with engine.begin() as conn:
        rid=conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(ctx['runs'][0])}).scalar_one()
        name='admin_'+uuid.uuid4().hex[:10]
        conn.execute(text("INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'admin',:password)"),{'id':uuid.uuid4(),'name':name,'password':hash_password('synthetic-password')})
    with TestClient(ctx['app'],headers=ORIGIN) as admin, TestClient(ctx['app'],headers=ORIGIN) as anonymous:
        assert admin.post('/api/auth/login',json={'username':name,'password':'synthetic-password'}).status_code==200
        for client,code in ((admin,404),(anonymous,401)):
            assert client.get(f'/api/image-records/{rid}').status_code==code
            assert client.put(f'/api/image-records/{rid}/organization',json={'expected_version':0,'archived':True}).status_code==code
        assert admin.get('/api/image-records-recent').json()['items']==[]
        assert a.get(f'/api/image-records/{rid}').status_code==200


def test_upgrade_old_records_and_repeat_migration(ctx, tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    url=make_url(os.environ['VISION_V14_TEST_URL'])
    assert (url.host,url.port,url.database)==('127.0.0.1',15611,'vision_v14_mock')
    dbname='vision_v14_upgrade_'+uuid.uuid4().hex[:12]
    admin=create_engine(url,isolation_level='AUTOCOMMIT')
    with admin.connect() as conn: conn.exec_driver_sql(f'CREATE DATABASE {dbname}')
    upgrade=create_engine(url.set(database=dbname))
    migrations=tmp_path/'migrations';migrations.mkdir()
    for file in sorted((ROOT/'apps/api/migrations').glob('[0-9][0-9][0-9]_*.sql')):
        if int(file.name[:3])<=12: (migrations/file.name).write_text(file.read_text())
    with upgrade.begin() as conn:
        apply_migrations(conn,migrations)
        owner,inp,rid=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
        conn.execute(text("INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,'old-synthetic','user','x')"),{'id':owner})
        conn.execute(text("INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','旧来源','未知','a','b',2,2,1,:storage)"),{'id':inp,'owner':owner,'storage':uuid.uuid4().hex})
        conn.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)'),{'id':rid,'owner':owner,'input':inp})
        old=conn.execute(text('SELECT id,owner_id,input_id,created_at,updated_at FROM vision_image_records WHERE id=:id'),{'id':rid}).one()
        (migrations/'013_record_organization.sql').write_text((ROOT/'apps/api/migrations/013_record_organization.sql').read_text())
        apply_migrations(conn,migrations);apply_migrations(conn,migrations)
        new=conn.execute(text('SELECT id,owner_id,input_id,created_at,updated_at,display_name,archived,metadata_version FROM vision_image_records WHERE id=:id'),{'id':rid}).one()
        assert tuple(new[:5])==tuple(old) and new[5:] == (None,False,0)
    upgrade.dispose();admin.dispose()


def test_cursor_bound_to_session_and_expired_session_denied(ctx):
    a=ctx['a'];engine=ctx['engine'];run=ctx['runs'][0]
    with engine.begin() as conn:
        owner=conn.execute(text('SELECT owner_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(run)}).scalar_one()
        username=conn.execute(text('SELECT username FROM vision_users WHERE id=:id'),{'id':owner}).scalar_one()
        inp=conn.execute(text('SELECT input_id FROM vision_image_records WHERE owner_id=:id LIMIT 1'),{'id':owner}).scalar_one()
        input_row=conn.execute(text('SELECT * FROM vision_image_inputs WHERE id=:id'),{'id':inp}).mappings().one()
        for n in range(20):
            iid=uuid.uuid4()
            conn.execute(text('INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,:kind,:label,:view,:ih,:sh,:w,:h,:size,:key)'),{'id':iid,'owner':owner,'kind':input_row['source_kind'],'label':input_row['source_label'],'view':input_row['view_evidence'],'ih':input_row['input_sha256'],'sh':input_row['saved_sha256'],'w':input_row['width'],'h':input_row['height'],'size':input_row['bytes'],'key':uuid.uuid4().hex})
            conn.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)'),{'id':uuid.uuid4(),'owner':owner,'input':iid})
    page=a.get('/api/image-records',params={'cursor':'','mode':'active'}).json();cursor=page['next_cursor'];assert cursor
    with TestClient(ctx['app'],headers=ORIGIN) as other:
        assert other.post('/api/auth/login',json={'username':username,'password':'synthetic-password'}).status_code==200
        assert other.get('/api/image-records',params={'cursor':cursor,'mode':'active'}).status_code==400
        with engine.begin() as conn: conn.execute(text("UPDATE vision_sessions SET expires_at=now()-interval '1 second' WHERE user_id=:id"),{'id':owner})
        assert other.get('/api/image-records',params={'cursor':'','mode':'active'}).status_code==401
        assert other.get('/api/image-records-recent').status_code==401


def test_recent_five_uses_timestamps_and_id_tiebreak_without_starting_runs(ctx):
    a=ctx['a'];engine=ctx['engine']
    with engine.begin() as conn:
        owner=conn.execute(text('SELECT owner_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(ctx['runs'][0])}).scalar_one()
        src=conn.execute(text('SELECT * FROM vision_image_inputs WHERE owner_id=:id LIMIT 1'),{'id':owner}).mappings().one()
        for n in range(5):
            inp,rid,run=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
            conn.execute(text('INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,:kind,:label,:view,:ih,:sh,:w,:h,:size,:key)'),{'id':inp,'owner':owner,'kind':src['source_kind'],'label':src['source_label'],'view':src['view_evidence'],'ih':src['input_sha256'],'sh':src['saved_sha256'],'w':src['width'],'h':src['height'],'size':src['bytes'],'key':uuid.uuid4().hex})
            conn.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id,archived) VALUES(:id,:owner,:input,:archived)'),{'id':rid,'owner':owner,'input':inp,'archived':n==4})
            conn.execute(text("INSERT INTO vision_research_runs(id,record_id,owner_id,status) VALUES(:id,:rid,:owner,'queued')"),{'id':run,'rid':rid,'owner':owner})
        conn.execute(text("UPDATE vision_image_records SET updated_at='2026-01-01T00:00:00Z' WHERE owner_id=:owner"),{'owner':owner})
        conn.execute(text("UPDATE vision_research_runs SET updated_at='2026-01-01T00:00:00Z' WHERE owner_id=:owner"),{'owner':owner})
        selected=conn.execute(text('SELECT r.id FROM vision_image_records r JOIN vision_research_runs run ON run.record_id=r.id WHERE r.owner_id=:owner AND NOT r.archived ORDER BY r.id DESC LIMIT 5'),{'owner':owner}).scalars().all()
        before=conn.execute(text('SELECT count(*) FROM vision_research_runs WHERE owner_id=:owner'),{'owner':owner}).scalar_one()
    result=a.get('/api/image-records-recent').json()['items']
    assert [x['id'] for x in result]==[str(x) for x in selected]
    with engine.connect() as conn: assert conn.execute(text('SELECT count(*) FROM vision_research_runs WHERE owner_id=:owner'),{'owner':owner}).scalar_one()==before


def test_new_account_empty_and_only_unrun_records(ctx):
    engine=ctx['engine'];owner=uuid.uuid4();name='empty_'+uuid.uuid4().hex[:12]
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,'user',:password)"),{'id':owner,'name':name,'password':hash_password('synthetic-password')})
    with TestClient(ctx['app'],headers=ORIGIN) as client:
        assert client.post('/api/auth/login',json={'username':name,'password':'synthetic-password'}).status_code==200
        assert client.get('/api/image-records-recent').json()['items']==[]
        assert client.get('/api/image-records',params={'cursor':'','mode':'active'}).json()['counts']=={'active':0,'archived':0}
        with engine.begin() as conn:
            inp=uuid.uuid4();conn.execute(text("INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload','合成来源','未知','a','b',2,2,1,:key)"),{'id':inp,'owner':owner,'key':uuid.uuid4().hex})
            conn.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)'),{'id':uuid.uuid4(),'owner':owner,'input':inp})
        assert client.get('/api/image-records-recent').json()['items']==[]
        assert client.get('/api/image-records',params={'cursor':'','mode':'active'}).json()['counts']=={'active':1,'archived':0}


def test_duplicate_names_and_concurrent_name_archive(ctx):
    a=ctx['a'];engine=ctx['engine']
    with engine.connect() as conn:
        records=[str(conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'),{'id':uuid.UUID(run)}).scalar_one()) for run in ctx['runs'][:2]]
    for rid in records:
        assert a.put(f'/api/image-records/{rid}/organization',json={'expected_version':0,'display_name':'重复名称'}).status_code==200
    assert all(a.get(f'/api/image-records/{rid}').json()['display_name']=='重复名称' for rid in records)
    rid=records[0]
    def change(body):return a.put(f'/api/image-records/{rid}/organization',json={'expected_version':1,**body})
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(change,[{'display_name':'另一名称'},{'archived':True}]))
    assert sorted(r.status_code for r in results)==[200,409]
    current=a.get(f'/api/image-records/{rid}').json()
    assert (current['display_name']=='另一名称') != current['archived']
    assert current['metadata_version']==2


def test_upgrade_preserves_two_old_summary_reports(ctx, tmp_path):
    from sqlalchemy.engine import make_url

    from medical_vision_api.config import Settings
    from medical_vision_api.main import create_app
    url=make_url(os.environ['VISION_V14_TEST_URL']);assert (url.host,url.port,url.database)==('127.0.0.1',15611,'vision_v14_mock')
    dbname='vision_v14_oldreports_'+uuid.uuid4().hex[:12]
    admin=create_engine(url,isolation_level='AUTOCOMMIT')
    with admin.connect() as conn:conn.exec_driver_sql(f'CREATE DATABASE {dbname}')
    dburl=url.set(database=dbname);engine=create_engine(dburl)
    migrations=tmp_path/'old-migrations';migrations.mkdir()
    for f in (ROOT/'apps/api/migrations').glob('[0-9][0-9][0-9]_*.sql'):
        if int(f.name[:3])<=12:(migrations/f.name).write_text(f.read_text())
    with engine.begin() as conn:
        apply_migrations(conn,migrations)
        conn.execute(text("INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,'v14-old-account','user',:password)"),{'id':uuid.uuid4(),'password':hash_password('synthetic-password')})
    image=io.BytesIO();Image.new('RGB',(32,24),'orange').save(image,'PNG')
    oldapp=create_app(Settings(dburl.render_as_string(hide_password=False)),run_check_worker=False)
    with TestClient(oldapp,headers=ORIGIN) as client:
        assert client.post('/api/auth/login',json={'username':'v14-old-account','password':'synthetic-password'}).status_code==200
        staged=client.post('/api/image-inputs',files={'file':('synthetic.png',image.getvalue(),'image/png')});assert staged.status_code==200,staged.text
        confirmed=client.post('/api/image-inputs/'+staged.json()['id']+'/confirm',json={'confirmed':True});assert confirmed.status_code==200
        started=client.post('/api/image-records/'+confirmed.json()['id']+'/run');assert started.status_code==200
        root='/api/research-runs/'+started.json()['id'];turn=send(client,root,'E3 的分数及胸腔积液的概念是什么？');assert turn.status_code==202
        source=client.post(root+'/summary-sources',json={'kind':'answer','base':'machine','turn_id':turn.json()['id']});assert source.status_code==200,source.text
        head=client.get(root+'/revision-head').json();body={'base_revision_id':None,'source_digest':head['source_digest'],'items':{f'E{i}':{'text':None,'opinion':'未复核','reason':''} for i in range(1,6)},'note':'旧版一','summary':[source.json()['source']]}
        one=client.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())});assert one.status_code==201,one.text
        body.update({'base_revision_id':one.json()['revision']['id'],'note':'旧版二'})
        two=client.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())});assert two.status_code==201,two.text
        reports=[]
        for saved in (one,two):
            rev=saved.json()['revision']['id'];attempt=client.get(root+f'/revisions/{rev}/report/attempts').json()['items'][0]['id'];path=root+f'/revisions/{rev}/report/attempts/{attempt}/snapshot';response=client.get(path);assert response.status_code==200;reports.append((path,response.json()))
        (migrations/'013_record_organization.sql').write_text((ROOT/'apps/api/migrations/013_record_organization.sql').read_text())
        with engine.begin() as conn:apply_migrations(conn,migrations);apply_migrations(conn,migrations)
        for path,before in reports:assert client.get(path).json()==before
        info=client.get('/api/image-records/'+confirmed.json()['id']).json()
        assert info['display_name']==info['source_label'] and not info['archived'] and info['metadata_version']==0
    engine.dispose();admin.dispose()
