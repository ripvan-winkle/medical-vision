"""QA supplement: isolated concurrency, ownership matrix, v13 rollback reads."""
import io
import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from test_records_v14 import ORIGIN, ROOT, ctx, send  # noqa: F401

from medical_vision_api.config import Settings
from medical_vision_api.identity import hash_password
from medical_vision_api.main import create_app
from medical_vision_api.manage import apply_migrations


def rid_for(ctx, run):
    with ctx['engine'].connect() as conn:
        return str(conn.execute(text('SELECT record_id FROM vision_research_runs WHERE id=:id'), {'id':uuid.UUID(run)}).scalar_one())


def test_cas_archive_restore_rename_and_duplicate(ctx):
    client=ctx['a']; rid=rid_for(ctx, ctx['runs'][0]); base=f'/api/image-records/{rid}'
    def state(): return client.get(base).json()
    def write(version, fields): return client.put(base+'/organization',json={'expected_version':version,**fields})
    def race(first, second):
        before=state(); version=before['metadata_version']
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda body:write(version,body), [first,second]))
        assert sorted(r.status_code for r in results)==[200,409]
        after=state(); assert after['metadata_version']==version+1
        winner=next(r.json() for r in results if r.status_code==200)
        loser=next(r.json() for r in results if r.status_code==409)
        assert loser['current']['metadata_version']==after['metadata_version']
        assert (winner['display_name'],winner['archived'])==(after['display_name'],after['archived'])
        return after
    race({'archived':True},{'display_name':'race archive'})
    cur=state()
    if not cur['archived']: assert write(cur['metadata_version'],{'archived':True}).status_code==200
    race({'archived':False},{'display_name':'race restore'})
    cur=state()
    if not cur['archived']: assert write(cur['metadata_version'],{'archived':True}).status_code==200
    race({'archived':False},{'archived':False})
    cur=state(); same=write(cur['metadata_version'],{'archived':False})
    assert same.status_code==200 and same.json()['outcome']=='unchanged'
    assert same.json()['metadata_version']==cur['metadata_version'] and datetime.fromisoformat(same.json()['updated_at'])==datetime.fromisoformat(cur['updated_at'])
    race({'archived':True},{'archived':True})
    cur=state(); same=write(cur['metadata_version'],{'archived':True})
    assert same.status_code==200 and same.json()['outcome']=='unchanged' and datetime.fromisoformat(same.json()['updated_at'])==datetime.fromisoformat(cur['updated_at'])
    race({'archived':False},{'display_name':'restore and rename','archived':False})
    for initial in (False,True):
        cur=state()
        if cur['archived'] != initial: assert write(cur['metadata_version'],{'archived':initial}).status_code==200
        cur=state(); version=cur['metadata_version']
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda value, version=version:write(version,{'archived':value}),[True,False]))
        assert sorted(r.status_code for r in results) in ([200,200],[200,409])
        after=state(); assert after['metadata_version']==version+1 and after['archived'] is (not initial)
        for result in results:
            if result.status_code==409: assert result.json()['current']['metadata_version']==version+1


def test_owner_admin_anon_expired_matrix(ctx):
    a,b,engine=ctx['a'],ctx['b'],ctx['engine']; ra,rb=ctx['runs'][0],ctx['runs'][2]; ia,ib=rid_for(ctx,ra),rid_for(ctx,rb)
    revisions={}
    for client,run in [(a,ra),(b,rb)]:
        root=f'/api/research-runs/{run}'
        turn=send(client,root,'E1 来源是什么'); assert turn.status_code==202
        source=client.post(root+'/summary-sources',json={'kind':'answer','base':'machine','turn_id':turn.json()['id']}); assert source.status_code==200
        head=client.get(root+'/revision-head').json()
        body={'base_revision_id':None,'source_digest':head['source_digest'],'items':{f'E{i}':{'text':None,'opinion':'未复核','reason':''} for i in range(1,6)},'note':'合成权限','summary':[source.json()['source']]}
        saved=client.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())}); assert saved.status_code==201,saved.text
        rev=saved.json()['revision']['id']; attempt=client.get(root+f'/revisions/{rev}/report/attempts').json()['items'][0]['id']
        revisions[run]=(rev,attempt)
    names=['qa_admin_'+uuid.uuid4().hex[:8],'qa_exp_'+uuid.uuid4().hex[:8]]
    with engine.begin() as conn:
        for name,role in zip(names,['admin','user'],strict=True):
            conn.execute(text('INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,:name,:role,:password)'),{'id':uuid.uuid4(),'name':name,'role':role,'password':hash_password('synthetic-password')})
    with TestClient(ctx['app'],headers=ORIGIN) as admin, TestClient(ctx['app'],headers=ORIGIN) as anonymous, TestClient(ctx['app'],headers=ORIGIN) as expired:
        for c,n in [(admin,names[0]),(expired,names[1])]: assert c.post('/api/auth/login',json={'username':n,'password':'synthetic-password'}).status_code==200
        with engine.begin() as conn: conn.execute(text("UPDATE vision_sessions SET expires_at=now()-interval '1 second' WHERE user_id=(SELECT id FROM vision_users WHERE username=:name)"),{'name':names[1]})
        for client,owner,record,run,expected in [(a,'A',ia,ra,200),(a,'A',ib,rb,404),(b,'B',ia,ra,404),(b,'B',ib,rb,200),(admin,'admin',ia,ra,404),(admin,'admin',ib,rb,404),(anonymous,'anonymous',ia,ra,401),(anonymous,'anonymous',ib,rb,401),(expired,'expired',ia,ra,401),(expired,'expired',ib,rb,401)]:
            urls=[f'/api/image-records/{record}',f'/api/image-records/{record}/image',f'/api/image-records/{record}/thumbnail',f'/api/research-runs/{run}',f'/api/research-runs/{run}/revisions']
            rev,attempt=revisions[run]
            urls += [f'/api/research-runs/{run}/revisions/{rev}',f'/api/research-runs/{run}/revisions/{rev}/check',f'/api/research-runs/{run}/revisions/{rev}/report/attempts/{attempt}/snapshot']
            for url in urls:
                response=client.get(url); assert response.status_code==expected,(owner,url,response.status_code,response.text[:200])
            ver=client.get(f'/api/image-records/{record}').json().get('metadata_version',0) if expected==200 else 0
            for fields in [{'display_name':f'{owner} qa synthetic'},{'archived':True},{'archived':False}]:
                response=client.put(f'/api/image-records/{record}/organization',json={'expected_version':ver,**fields})
                assert response.status_code==expected,(owner,fields,response.status_code,response.text)
                if expected==200: ver=response.json()['metadata_version']


def test_old_v13_reads_upgraded_two_revisions(ctx,tmp_path,monkeypatch):
    mainurl=make_url(os.environ['VISION_V14_TEST_URL']); assert (mainurl.host,mainurl.port,mainurl.database)==('127.0.0.1',15611,'vision_v14_mock')
    name='vision_v14_qaold_'+uuid.uuid4().hex[:10]; admin=create_engine(mainurl,isolation_level='AUTOCOMMIT')
    with admin.connect() as conn: conn.exec_driver_sql(f'CREATE DATABASE {name}')
    url=mainurl.set(database=name).render_as_string(hide_password=False); engine=create_engine(url)
    migrations=tmp_path/'migrations';migrations.mkdir()
    for f in (ROOT/'apps/api/migrations').glob('[0-9][0-9][0-9]_*.sql'):
        if int(f.name[:3])<=12: (migrations/f.name).write_text(f.read_text())
    with engine.begin() as conn:
        conn.execute(text('CREATE TABLE vision_v14_mock_marker (marker text NOT NULL)'))
        conn.execute(text('INSERT INTO vision_v14_mock_marker VALUES (:marker)'),{'marker':os.environ['VISION_V14_TEST_MARKER']})
        apply_migrations(conn,migrations)
        conn.execute(text("INSERT INTO vision_users(id,username,role,password_hash) VALUES(:id,'qa-v13-synthetic','user',:p)"),{'id':uuid.uuid4(),'p':hash_password('synthetic-password')})
    image=io.BytesIO();Image.new('RGB',(32,24),'orange').save(image,'PNG')
    with TestClient(create_app(Settings(url),run_check_worker=False),headers=ORIGIN) as client:
        assert client.post('/api/auth/login',json={'username':'qa-v13-synthetic','password':'synthetic-password'}).status_code==200
        staged=client.post('/api/image-inputs',files={'file':('synthetic.png',image.getvalue(),'image/png')});assert staged.status_code==200
        confirmed=client.post('/api/image-inputs/'+staged.json()['id']+'/confirm',json={'confirmed':True});assert confirmed.status_code==200
        started=client.post('/api/image-records/'+confirmed.json()['id']+'/run');assert started.status_code==200
        root='/api/research-runs/'+started.json()['id'];turn=send(client,root,'E3 的分数及胸腔积液的概念是什么？');assert turn.status_code==202
        source=client.post(root+'/summary-sources',json={'kind':'answer','base':'machine','turn_id':turn.json()['id']});assert source.status_code==200
        head=client.get(root+'/revision-head').json();body={'base_revision_id':None,'source_digest':head['source_digest'],'items':{f'E{i}':{'text':None,'opinion':'未复核','reason':''} for i in range(1,6)},'note':'旧版一','summary':[source.json()['source']]}
        one=client.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())});assert one.status_code==201
        body.update({'base_revision_id':one.json()['revision']['id'],'note':'旧版二'})
        two=client.post(root+'/revisions',json=body,headers={'Idempotency-Key':str(uuid.uuid4())});assert two.status_code==201
        paths=[root,root+'/revisions']
        for saved in (one,two):
            rev=saved.json()['revision']['id'];attempts=client.get(root+f'/revisions/{rev}/report/attempts').json()['items'];assert attempts
            paths.extend([root+f'/revisions/{rev}',root+f'/revisions/{rev}/check',root+f'/revisions/{rev}/report/attempts/{attempts[0]["id"]}/snapshot'])
        before={path:client.get(path).json() for path in paths}
    (migrations/'013_record_organization.sql').write_text((ROOT/'apps/api/migrations/013_record_organization.sql').read_text())
    with engine.begin() as conn: apply_migrations(conn,migrations);apply_migrations(conn,migrations)
    env=os.environ.copy();env.update({'VISION_V14_QA_OLD_URL':url,'PYTHONPATH':'/private/tmp/medical-vision-v13-candidate/apps/api/src','PYTHONDONTWRITEBYTECODE':'1','VISION_LOCAL_HTTP':'1','VISION_TRUSTED_ORIGIN':'http://127.0.0.1:15173'})
    result=subprocess.run([sys.executable,str(ROOT/'scripts/acceptance/v14/qa_v13_read.py')],input=json.dumps({'paths':paths}),text=True,capture_output=True,env=env,cwd=str(tmp_path),timeout=30,check=False)
    assert result.returncode==0,result.stderr
    after=json.loads(result.stdout);assert after['results']==before
    engine.dispose();admin.dispose()
