"""Use the normal bootstrap entry point with a fresh, private A-only credential."""
import getpass
import json
import os
import secrets
import sys
from pathlib import Path
from medical_vision_api import manage
root=Path('storage/local/v08-a')
credential=root/'credential.json'
if credential.exists():
    raise SystemExit('Refusing to replace existing isolated credential')
user='v08a_'+secrets.token_hex(6)
password=secrets.token_urlsafe(24)
fd=os.open(credential,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f: json.dump({'username':user,'password':password},f)
sys.argv=['manage','bootstrap-admin']
manage.input=lambda prompt: user
getpass.getpass=lambda prompt: password
manage.main()
