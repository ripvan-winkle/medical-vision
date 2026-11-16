"""One A-only synthetic chain through local test proxy and real API/PostgreSQL."""
import json
import time
from pathlib import Path
import httpx

root=Path('storage/local/v08-a')
creds=json.loads((root/'credential.json').read_text())
origin='http://127.0.0.1:15148'
with httpx.Client(base_url=origin,headers={'Origin':origin},timeout=20,trust_env=False) as c:
    def call(method,path,**kwargs):
        r=c.request(method,path,**kwargs)
        print(method,path.split('/')[2] if len(path.split('/'))>2 else path,r.status_code)
        r.raise_for_status()
        return r.json()
    call('GET','/api/ready')
    user=call('POST','/api/auth/login',json=creds)
    assert user['role']=='admin'
    me=call('GET','/api/auth/me')
    assert me['id']==user['id']
    samples=call('GET','/api/samples')
    assert len(samples)==5 and all(not item['available'] for item in samples)
    data=(root/'fixtures/synthetic.png').read_bytes()
    inp=call('POST','/api/image-inputs',files={'file':('synthetic.png',data,'image/png')})
    record=call('POST',f"/api/image-inputs/{inp['id']}/confirm",json={'confirmed':True})
    run=call('POST',f"/api/image-records/{record['id']}/run")
    for _ in range(60):
        response=c.get('/api/research-runs/'+run['id']); response.raise_for_status(); result=response.json()
        if result['status'] in ('succeeded','failed'): break
        time.sleep(.5)
    assert result['status']=='succeeded', result['status']
    assert result['evidence']['is_synthetic'] is True
    print('run: succeeded; synthetic evidence: true; stages:',len(result['stages']))
    call('POST','/api/auth/logout',json={})
    assert c.get('/api/auth/me').status_code==401
    print('logout: session revoked')
