"""Seed two real v13 formal saves using the old application in a subprocess."""
import hashlib
import io
import json
import os
import uuid

import httpx
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.engine import make_url

from medical_vision_api import research
from medical_vision_api.config import Settings
from medical_vision_api.main import create_app

ORIGIN={"Origin":"http://127.0.0.1:15173"}
SCORES=[0.124857,0.3,None,0.7,0.9]


def send(client,root,question):
    return client.post(root+"/followups",json={"base":"machine","question":question},
                       headers={"Idempotency-Key":str(uuid.uuid4())})


def seed():
    url=make_url(os.environ["VISION_LEGACY_DATABASE_URL"])
    assert url.host=="127.0.0.1" and url.port in (15611,15631) and url.database.startswith("vision_v14_oldreports_")
    original_stage=research.run_stage
    original_send=httpx.Client.send
    def only_local(client,request,**kwargs):
        assert request.url.host=="testserver"
        return original_send(client,request,**kwargs)
    def stages(name,row,prior,**kwargs):
        if name=="cv":
            assert prior["prepare"]["synthetic"]
            return {"scores":SCORES,"model":"synthetic-v11","preprocessing":"synthetic-v11"}
        return original_stage(name,row,prior,**kwargs)
    httpx.Client.send=only_local
    research.run_stage=stages
    image=io.BytesIO();Image.new('RGB',(32,24),'orange').save(image,'PNG')
    os.environ["VISION_V03_TEST_IMAGE_HASHES"]=hashlib.sha256(image.getvalue()).hexdigest()
    oldapp=create_app(Settings(os.environ["VISION_LEGACY_DATABASE_URL"]),run_check_worker=False)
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
    print(json.dumps({"record":confirmed.json()["id"],"reports":reports},ensure_ascii=False))

if __name__=="__main__":
    seed()
