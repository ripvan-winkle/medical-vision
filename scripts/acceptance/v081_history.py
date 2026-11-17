"""Import this project's exact archived real snapshots, without new inference."""
import hashlib,json,secrets,uuid
from pathlib import Path
from PIL import Image
from sqlalchemy import text
from v081_fixtures import private_json
ROOT=Path(__file__).resolve().parents[2]

def import_history(engine,image_root,owner,runtime):
    archive=ROOT/'storage/local/v08-real'; evidence=archive/'evidence'
    proof=json.loads((ROOT/'docs/acceptance/v0.8.1-global-review/historical-real-evidence-check.json').read_text())
    for item in proof:
        p=ROOT/item['path']
        if hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:raise RuntimeError('Historical proof changed; import refused')
    names=json.loads((evidence/'matrix-v4-verified.json').read_text())
    images={hashlib.sha256(p.read_bytes()).hexdigest():p for p in (archive/'images').glob('*.png')}
    outcomes=[]
    with engine.begin() as c:
        for entry in names:
            raw=json.loads((evidence/('external-v4-'+entry['name']+'.json')).read_text()); original=raw['result']; ev=original['evidence']
            if original['status']!='succeeded' or ev['is_synthetic']:raise RuntimeError('Historical source is not completed real evidence')
            source=images.get(ev['saved_sha256'])
            if source is None:raise RuntimeError('Historical image missing')
            content=source.read_bytes();key=secrets.token_hex(16);dest=image_root/(key+'.png');dest.write_bytes(content);dest.chmod(0o600)
            with Image.open(source) as im:width,height=im.size
            input_id,record,run=uuid.uuid4(),uuid.uuid4(),uuid.uuid4()
            c.execute(text("INSERT INTO vision_image_inputs(id,owner_id,source_kind,source_label,view_evidence,input_sha256,saved_sha256,width,height,bytes,storage_key) VALUES(:id,:owner,'upload',:label,'历史已批准研究素材；本次仅导入',:input,:saved,:w,:h,:size,:key)"),{'id':input_id,'owner':owner,'label':'历史真实结果导入·'+entry['name']+'（原运行 '+original['id']+'）','input':ev['input_sha256'],'saved':ev['saved_sha256'],'w':width,'h':height,'size':len(content),'key':key})
            c.execute(text('INSERT INTO vision_image_records(id,owner_id,input_id) VALUES(:id,:owner,:input)'),{'id':record,'owner':owner,'input':input_id})
            c.execute(text("INSERT INTO vision_research_runs(id,record_id,owner_id,status,created_at,updated_at) VALUES(:id,:record,:owner,'succeeded',:created,:updated)"),{'id':run,'record':record,'owner':owner,'created':original['created_at'],'updated':original['updated_at']})
            for i,s in enumerate(original['stages']):
                c.execute(text('INSERT INTO vision_research_stages(run_id,name,position,status,result,error_code) VALUES(:run,:name,:pos,:status,CAST(:result AS jsonb),:error)'),{'run':run,'name':s['name'],'pos':i+1,'status':s['status'],'result':json.dumps(s['result'],ensure_ascii=False),'error':s['error_code']})
            c.execute(text('INSERT INTO vision_research_evidence(run_id,input_sha256,saved_sha256,model_version,preprocessing_version,is_synthetic,items) VALUES(:run,:input,:saved,:model,:prep,false,CAST(:items AS jsonb))'),{'run':run,'input':ev['input_sha256'],'saved':ev['saved_sha256'],'model':ev['model_version'],'prep':ev['preprocessing_version'],'items':json.dumps(ev['items'],ensure_ascii=False)})
            outcomes.append({'name':entry['name'],'route':'/runs/'+str(run),'original_run_id':original['id'],'imported_run_id':str(run),'record_id':str(record),'saved_sha256':ev['saved_sha256'],'archive_sha256':hashlib.sha256((evidence/('external-v4-'+entry['name']+'.json')).read_bytes()).hexdigest(),'classification':'历史真实结果导入；非本次新推理；新对象ID，原始分数/解释逐字保留'})
    private_json(runtime/'historical-import.json',outcomes)
    return outcomes
