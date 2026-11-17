"""User-authorized five-sample live service; per-attempt durable one-shot grants."""
from __future__ import annotations
import fcntl,hashlib,json,os,shutil
from pathlib import Path
from sqlalchemy import text
from medical_vision_api.explainer import ExplainerConfig,validate_url
from medical_vision_api.research import ExplanationService,evidence_fingerprint
from v081_fixtures import private_json
ROOT=Path(__file__).resolve().parents[2]


def configure(root):
    rows=json.loads((ROOT/'data/samples/approved/manifest.json').read_text())
    if len(rows)!=5 or not all(x.get('approved') for x in rows):raise RuntimeError('Five approved samples required')
    target=root/'real-samples';target.mkdir(exist_ok=True,mode=0o700)
    for row in rows:
        source=ROOT/'data/samples/approved'/row['path']
        if hashlib.sha256(source.read_bytes()).hexdigest()!=row['sha256']:raise RuntimeError('Approved sample hash mismatch')
        shutil.copy2(source,target/source.name);(target/source.name).chmod(0o600)
        row['path']=source.name
    private_json(target/'manifest.json',rows)
    cfg={}
    for line in (ROOT/'storage/local/v0.3-explainer.env').read_text().splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.removeprefix('export ').split('=',1);cfg[k.strip()]=v.strip().strip('\"\'')
    validate_url(cfg['VISION_EXPLAINER_BASE_URL'])
    if cfg['VISION_EXPLAINER_MODEL']!='qwen3.8-flash' or not cfg['VISION_EXPLAINER_API_KEY']:raise RuntimeError('Approved explainer configuration mismatch')
    private_json(root/'real-config.json',{'base_url':cfg['VISION_EXPLAINER_BASE_URL'],'model':cfg['VISION_EXPLAINER_MODEL'],'api_key':cfg['VISION_EXPLAINER_API_KEY'],'sample_hashes':[x['sha256'] for x in rows]})
    private_json(root/'real-authorized.json',{'date':'2026-11-17','user_authorization':'目前我会使用我们示例的五张图片进行跑流程 可以调用百炼模型 费用问题我已知晓并处理好','scope':'Manual start/retry on the five approved sample images in this dedicated local database only; text-only Evidence; no original pixels sent; each current explanation Attempt can consume once; no automatic retries.'})
    print('Five approved samples and real service configured; no inference or external call executed')


class SamplePermit:
    def __init__(self,root,engine,allowed):self.root=root;self.engine=engine;self.allowed=set(allowed)
    def consume(self,run_id,items):
        if not run_id or not (self.root/'real-authorized.json').exists():return False
        with self.engine.connect() as c:
            row=c.execute(text("SELECT i.source_kind,i.input_sha256,e.items,e.is_synthetic,s.current_attempt_id,s.status FROM vision_research_runs r JOIN vision_image_records rec ON rec.id=r.record_id AND rec.owner_id=r.owner_id JOIN vision_image_inputs i ON i.id=rec.input_id AND i.owner_id=r.owner_id JOIN vision_research_evidence e ON e.run_id=r.id JOIN vision_research_stages s ON s.run_id=r.id AND s.name='explanation' WHERE r.id=:id"),{'id':run_id}).mappings().first()
        if not row or row['source_kind']!='sample' or row['input_sha256'] not in self.allowed or row['is_synthetic'] or row['status']!='running' or not row['current_attempt_id'] or evidence_fingerprint(row['items'])!=evidence_fingerprint(items):return False
        key=str(row['current_attempt_id']);digest=evidence_fingerprint(items)
        fd=os.open(self.root/'external-ledger.lock',os.O_CREAT|os.O_RDWR,0o600)
        with os.fdopen(fd,'r+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            ledger=self.root/'external-ledger.json'
            data=json.loads(ledger.read_text()) if ledger.exists() else []
            if any(x['attempt_id']==key for x in data):return False
            # Reserve before external request; timeout/failure still consumes this Attempt.
            from datetime import datetime,UTC
            data.append({'run_id':str(run_id),'attempt_id':key,'evidence_sha256':digest,'reserved_at':datetime.now(UTC).isoformat(),'state':'reserved_once','sent_fields':['reference','label','score'],'image_sent':False})
            private_json(ledger,data)
        return True


def service(root,engine):
    cfg=json.loads((root/'real-config.json').read_text())
    return ExplanationService(ExplainerConfig(cfg['base_url'],cfg['model'],cfg['api_key']),authorized=True,source='external',permit=SamplePermit(root,engine,cfg['sample_hashes']))
