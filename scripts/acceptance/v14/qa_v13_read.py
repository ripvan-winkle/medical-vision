"""Read synthetic upgraded DB with the separately imported frozen v0.13 app."""
import json
import os
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

import medical_vision_api
from medical_vision_api.config import Settings
from medical_vision_api.main import create_app

pkg = Path(medical_vision_api.__file__).resolve()
assert str(pkg).startswith('/private/tmp/medical-vision-v13-candidate/apps/api/src/')
url = os.environ['VISION_V14_QA_OLD_URL']
parsed = make_url(url)
assert parsed.host == '127.0.0.1' and parsed.port == 15611 and parsed.database.startswith('vision_v14_qaold_')
engine = create_engine(url)
with engine.connect() as conn:
    assert conn.execute(text('SELECT marker FROM vision_v14_mock_marker')).scalar_one() == os.environ['VISION_V14_TEST_MARKER']
    assert conn.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_name='vision_image_records' AND column_name='metadata_version'")).scalar_one() == 1
engine.dispose()
orig = httpx.Client.send
def guarded(self, request, **kwargs):
    assert request.url.host == 'testserver', 'external HTTP forbidden'
    return orig(self, request, **kwargs)
httpx.Client.send = guarded
payload = json.load(sys.stdin)
app = create_app(Settings(url), run_check_worker=False)
with TestClient(app, headers={'Origin':'http://127.0.0.1:15173'}) as client:
    assert client.post('/api/auth/login', json={'username':'qa-v13-synthetic','password':'synthetic-password'}).status_code == 200
    results = {}
    for path in payload['paths']:
        response = client.get(path)
        assert response.status_code == 200, (path, response.status_code, response.text)
        results[path] = response.json()
print(json.dumps({'package':str(pkg),'results':results}, ensure_ascii=False))
