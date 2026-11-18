"""Exercise the dedicated local synthetic station; no real model or external HTTP."""
import hashlib
import json
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / 'storage/v14-station'
a = json.loads((STATE / 'accounts.json').read_text())['a']
base = 'http://127.0.0.1:18284'
assert (urlsplit(base).hostname, urlsplit(base).port) == ('127.0.0.1', 18284)
client = httpx.Client(base_url=base, headers={'Origin': 'http://127.0.0.1:15173'}, timeout=15)

def ok(response):
    response.raise_for_status()
    return response.json()

ok(client.post('/api/auth/login', json={'username': a['username'], 'password': a['password']}))
run = a['runs'][0]
root = f'/api/research-runs/{run}'
record = ok(client.get(root))['record_id']
record_url = f'/api/image-records/{record}'
versions = ok(client.get(root + '/revisions'))['items']
assert len(versions) == 2
reports = []
for v in versions:
    revision = v['id']
    check = ok(client.get(root + f'/revisions/{revision}/report/attempts'))['items'][0]['id']
    reports.append(root + f'/revisions/{revision}/report/attempts/{check}/snapshot')

def snapshots():
    return {
        'run': ok(client.get(root)),
        'draft': ok(client.get(root + '/draft')),
        'followups': ok(client.get(root + '/followups')),
        'revisions': [ok(client.get(root + '/revisions/' + x['id'])) for x in versions],
        'reports': [ok(client.get(url)) for url in reports],
    }

before = snapshots()
assert before['run']['evidence']['items'][2]['score'] is None
assert all(x['revision']['content'].get('summary') for x in before['reports'])
initial = ok(client.get(record_url))
version = initial['metadata_version']
counts_before = ok(client.get('/api/image-records', params={'mode':'active','cursor':''}))['counts']
for operation in ({'display_name':'成果保全合成'}, {'archived':True}, {'archived':False}):
    receipt = ok(client.put(record_url + '/organization', json={'expected_version':version, **operation}))
    version = receipt['metadata_version']
    assert snapshots() == before
    if operation.get('archived') is True:
        assert record not in [x['id'] for x in ok(client.get('/api/image-records-recent'))['items']]
        assert ok(client.get(record_url))['archived'] is True
        assert ok(client.get(root))['id'] == run
assert ok(client.get(record_url))['source_label'] == initial['source_label']
assert ok(client.get('/api/image-records', params={'mode':'active','cursor':''}))['counts'] == counts_before
# Explicitly synchronize a new synthetic draft after preserving the fixed reports.
draft = ok(client.get(root + '/draft'))
prior = draft['draft']
latest = ok(client.get(root + '/revision-head'))['latest']['id']
items = {f'E{i}': {'text':None,'opinion':'未复核','reason':''} for i in range(1,6)}
write = {'base':draft['base'], 'expected_revision':prior['revision'] if prior else 0, 'base_revision_id':latest, 'adopt_revision':bool(prior and prior.get('base_revision_id') != latest), 'items':items, 'note':'合成后续草稿', 'summary':before['reports'][0]['revision']['content']['summary']}
sync = ok(client.put(root + '/draft', json=write, headers={'Idempotency-Key':str(uuid.uuid4())}))
assert sync['outcome'] in ('applied','unchanged')
assert all(ok(client.get(url)) == value for url,value in zip(reports,before['reports'],strict=True))
assert ok(client.get(root + '/draft'))['draft']['content']['note'] == '合成后续草稿'
payload = json.dumps(before, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
evidence = {'synthetic':True,'run_id':run,'record_id':record,'revision_ids':[v['id'] for v in versions],'reports':reports,'snapshot_sha256':hashlib.sha256(payload).hexdigest(),'counts':counts_before,'unchanged_after':['rename','archive','restore'],'e3':None,'draft_sync':sync['outcome']}
path=ROOT/'docs/acceptance/v0.14/snapshot-preservation.json'
path.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(evidence,ensure_ascii=False))
