"""Persistent local review services. Exact resource ownership; never use dev DB."""
from __future__ import annotations
import fcntl,hashlib,json,os,secrets,signal,socket,subprocess,sys,time
from pathlib import Path
from urllib.request import urlopen
from sqlalchemy import create_engine,text
from v081_fixtures import seed,private_json
ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'storage/local/acceptance-review/runtime'
PORTAL=ROOT/'storage/local/acceptance-review/portal'
CONTAINER='medicalvision-v081-user-review-pg'
VOLUME='medicalvision-v081-user-review-data'
LABEL='medical-vision.review=v081-user-review'
IMAGE='postgres@sha256:87201f8f52bd05781bb86075ebb45674e96b1d08104d56402458c31289d0718d'
ORIGIN='http://vision-v081-acceptance.localhost:15190'
PYTHON=ROOT/'storage/envs/api/bin/python'

def run(args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def docker_json(kind,name):
 r=subprocess.run(['docker',kind,'inspect',name],capture_output=True,text=True)
 return json.loads(r.stdout)[0] if r.returncode==0 else None

def free(port):
 with socket.socket() as s:return s.connect_ex(('127.0.0.1',port))!=0

def env(mode='candidate'):
 password=(WORK/'db-password').read_text().strip()
 out={k:v for k,v in os.environ.items() if not k.startswith('VISION_')}
 out.update(VISION_DATABASE_URL=f'postgresql+psycopg://vision_app:{password}@127.0.0.1:15490/vision_app',VISION_IMAGE_ROOT=str(WORK/'images'),VISION_SAMPLE_MANIFEST=str(WORK/'samples/manifest.json'),VISION_TRUSTED_ORIGIN='http://127.0.0.1:15173',VISION_LOCAL_HTTP='1',VISION_REVIEW_ROOT=str(WORK),PYTHONPATH=str(ROOT/'apps/api/src')+os.pathsep+str(ROOT/'scripts/acceptance'))
 if mode!='missing':out.update(VISION_V03_CV_PYTHON=str(PYTHON),VISION_V03_CV_MANIFEST=str(WORK/('candidate.manifest.json' if mode=='candidate' else 'invalid.manifest.json')),VISION_V03_CV_WEIGHTS=str(WORK/'weights-sentinel'))
 if (WORK/'real-config.json').exists():
  out['VISION_SAMPLE_MANIFEST']=str(WORK/'real-samples/manifest.json')
  if mode=='candidate':
   model=ROOT.parent/'medical-imaging-data/runs/v015-final-20261012-001-output'
   out.update(VISION_REVIEW_REAL='1',VISION_V03_CV_PYTHON=str(ROOT/'storage/probes/v00/baseline/env/bin/python'),VISION_V03_CV_MANIFEST=str(model/'final.manifest.json'),VISION_V03_CV_WEIGHTS=str(model/'final.weights.pt'))
 return out

def database():
 inspect=docker_json('container',CONTAINER)
 if inspect:
  if inspect['Config'].get('Labels',{}).get('medical-vision.review')!='v081-user-review':raise RuntimeError('Container ownership mismatch')
  if not (WORK/'db-password').exists():raise RuntimeError('Existing DB password missing; refusing replacement')
 else:
  if not free(15490):raise RuntimeError('Port 15490 already occupied')
  volume=docker_json('volume',VOLUME)
  if volume:raise RuntimeError('Unattached existing volume: inspect before initialization')
  WORK.mkdir(parents=True,exist_ok=True);os.chmod(WORK,0o700)
  if not (WORK/'db-password').exists():
   fd=os.open(WORK/'db-password',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
   with os.fdopen(fd,'w') as f:f.write(secrets.token_hex(32))
  fd=os.open(WORK/'database.env',os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
  with os.fdopen(fd,'w') as f:f.write('POSTGRES_PASSWORD='+(WORK/'db-password').read_text().strip()+'\n')
  run(['docker','volume','create','--label',LABEL,VOLUME],stdout=subprocess.DEVNULL)
  run(['docker','run','-d','--name',CONTAINER,'--label',LABEL,'--publish','127.0.0.1:15490:5432','--env-file',WORK/'database.env','--env','POSTGRES_DB=vision_app','--env','POSTGRES_USER=vision_app','--mount',f'type=volume,source={VOLUME},target=/var/lib/postgresql/data','--health-cmd','pg_isready -h 127.0.0.1 -U vision_app -d vision_app','--health-interval','2s','--health-retries','30',IMAGE],stdout=subprocess.DEVNULL)
 run(['docker','start',CONTAINER],stdout=subprocess.DEVNULL)
 for _ in range(30):
  d=docker_json('container',CONTAINER)
  if d['State'].get('Health',{}).get('Status')=='healthy':return
  time.sleep(1)
 raise RuntimeError('Review PostgreSQL health failed')

def alive(pid,args):
 r=subprocess.run(['ps','-p',str(pid),'-o','command='],capture_output=True,text=True)
 return r.returncode==0 and all(str(a) in r.stdout for a in args)

def start():
 WORK.mkdir(parents=True,exist_ok=True);os.chmod(WORK,0o700)
 pidfile=WORK/'services.json'
 if pidfile.exists():
  procs=json.loads(pidfile.read_text())
  if all(alive(p['pid'],p['match']) for p in procs):print('Review services already running; existing data preserved');status();return
  stop_services()
 for port in [15190,15191,15192,18290,18291,18292]:
  if not free(port):raise RuntimeError(f'Port {port} occupied; no existing process stopped')
 database();configured=env();os.environ.update({k:v for k,v in configured.items() if k.startswith('VISION_')})
 run([PYTHON,'-m','medical_vision_api.manage','migrate'],env=configured)
 seed(WORK)
 (WORK/'faults').mkdir(exist_ok=True)
 hashes=[]
 for p in list((WORK/'samples').glob('*.png'))+list((WORK/'materials').glob('*.png'))+list((WORK/'materials').glob('*.jpg')):
  if p.name!='invalid.png':hashes.append(hashlib.sha256(p.read_bytes()).hexdigest())
 private_json(WORK/'synthetic-hashes.json',hashes)
 manifest=ROOT.parent/'medical-imaging-data/runs/v015-final-20261012-001-output/final.manifest.json'
 from medical_vision_api.cv_contract import MANIFEST_SHA256
 if not manifest.exists() or hashlib.sha256(manifest.read_bytes()).hexdigest()!=MANIFEST_SHA256:raise RuntimeError('Pinned model metadata missing; no candidate shown')
 (WORK/'candidate.manifest.json').write_bytes(manifest.read_bytes());(WORK/'invalid.manifest.json').write_text('{}');(WORK/'weights-sentinel').touch()
 run(['npm','run','build'],cwd=ROOT/'apps/web')
 run([PYTHON,ROOT/'scripts/build_review_portal.py'])
 from v081_scenarios import publish
 publish(WORK)
 procs=[]
 try:
  for i,mode in enumerate(['candidate','missing','invalid']):
   commands=[([PYTHON,'-m','uvicorn','v081_app:create_fixture','--factory','--host','127.0.0.1','--port',str(18290+i)],['v081_app:create_fixture',str(18290+i)],f'api-{mode}'),(['node',ROOT/'scripts/acceptance/v081_proxy.mjs',WORK,ROOT/'apps/web/dist',PORTAL,str(15190+i),str(18290+i)],['v081_proxy.mjs',str(15190+i)],f'web-{mode}')]
   for cmd,match,name in commands:
    with open(WORK/(name+'.log'),'ab') as log:p=subprocess.Popen([str(x) for x in cmd],env=env(mode),cwd=ROOT,stdout=log,stderr=log,start_new_session=True)
    procs.append({'pid':p.pid,'match':match,'name':name});private_json(pidfile,procs)
  for _ in range(30):
   try:
    if all(json.load(urlopen(f'http://127.0.0.1:{18290+i}/api/ready',timeout=1))['status']=='ready' for i in range(3)):break
   except Exception:time.sleep(1)
  else:raise RuntimeError('API startup failed; see isolated logs')
 except BaseException:stop_services();raise
 print('Local acceptance started: '+ORIGIN+'/acceptance/');print('Account file: '+str(WORK/'accounts.json'));status()

def stop_services():
 p=WORK/'services.json'
 if not p.exists():return
 procs=json.loads(p.read_text())
 for x in procs:
  if alive(x['pid'],x['match']):os.kill(x['pid'],signal.SIGTERM)
 for _ in range(20):
  if not any(alive(x['pid'],x['match']) for x in procs):break
  time.sleep(.25)
 if any(alive(x['pid'],x['match']) for x in procs):raise RuntimeError('Service still stopping; retained PID metadata')
 p.unlink()

def status():
 d=docker_json('container',CONTAINER)
 result={'url':ORIGIN+'/acceptance/','database':d['State'].get('Health',{}).get('Status') if d and d['State']['Running'] else 'stopped','ports':{str(p):not free(p) for p in [15190,15191,15192,18290,18291,18292,15490]},'fixtures':(WORK/'.fixtures-ready.json').exists(),'accounts_file':str(WORK/'accounts.json'),'credentials_printed':False,'real_five_samples_enabled':(WORK/'real-config.json').exists(),'external_attempts_reserved':len(json.loads((WORK/'external-ledger.json').read_text())) if (WORK/'external-ledger.json').exists() else 0}
 if d and d['State']['Running']:
  engine=create_engine(env()['VISION_DATABASE_URL'])
  with engine.connect() as c:result.update(users=c.execute(text('SELECT count(*) FROM vision_users')).scalar_one(),records=c.execute(text('SELECT count(*) FROM vision_image_records')).scalar_one(),revisions=c.execute(text('SELECT count(*) FROM vision_revisions')).scalar_one())
  engine.dispose()
 print(json.dumps(result,ensure_ascii=False,indent=2))

def fault(name):
 simple={'draft-receipt','save-receipt','records-error','slow-login','version-check-fail'}
 if name in simple:(WORK/'faults'/name).touch()
 elif name=='clear':
  for p in (WORK/'faults').iterdir():p.unlink()
 elif name in {'image-hide','image-show'}:
  scene=json.loads((WORK/'scenes.json').read_text())['S06']['runs']['missing_image'];p=Path(scene['private_image_path']);held=Path(scene['private_held_path'])
  if not p.resolve().is_relative_to(WORK/'images') or not held.resolve().is_relative_to(WORK/'images'):raise RuntimeError('Image scope mismatch')
  src,dst=(p,held) if name=='image-hide' else (held,p)
  if src.exists():src.rename(dst)
 elif name in {'expire-a','draft-expire'}:
  engine=create_engine(env()['VISION_DATABASE_URL'])
  with engine.begin() as conn:
   if name=='expire-a':conn.execute(text("UPDATE vision_sessions SET expires_at=now()-interval '1 second' WHERE user_id=(SELECT id FROM vision_users WHERE username='review_a')"))
   else:
    scene=json.loads((WORK/'scenes.json').read_text())['S05']['runs']['draft'];conn.execute(text("UPDATE vision_review_drafts SET expires_at=now()-interval '1 second' WHERE run_id=:run"),{'run':scene['run_id']})
  engine.dispose()
 else:raise RuntimeError('Unknown fault command')
 print('Only review environment changed: '+name)

def main():
 command=sys.argv[1] if len(sys.argv)>1 else 'status'
 WORK.mkdir(parents=True,exist_ok=True);os.chmod(WORK,0o700)
 with open(WORK/'.service.lock','w') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  if command=='start':start()
  elif command=='status':status()
  elif command=='stop':
   stop_services();d=docker_json('container',CONTAINER)
   if d:
    if d['Config'].get('Labels',{}).get('medical-vision.review')!='v081-user-review':raise RuntimeError('Refuse unrelated container')
    run(['docker','stop',CONTAINER],stdout=subprocess.DEVNULL)
   print('Stopped; accounts, records and volume preserved')
  elif command=='fault' and len(sys.argv)==3:fault(sys.argv[2])
  elif command=='configure-real':
   from v081_real import configure
   configure(WORK)
  elif command=='scenarios':
   from v081_scenarios import publish
   publish(WORK)
  else:raise RuntimeError('Usage: v081.sh start|status|stop|scenarios|fault <name>')
if __name__=='__main__':
 try:main()
 except Exception as exc:
  if isinstance(exc,RuntimeError):print(str(exc),file=sys.stderr)
  else:print('Review operation failed: '+type(exc).__name__+'; inspect local logs, no destructive reset performed',file=sys.stderr)
  sys.exit(1)
