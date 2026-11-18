import json,re,unicodedata,hashlib
from pathlib import Path
from pypdf import PdfReader
root=Path(__file__).resolve().parent
def norm(v):
 return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(v))).translate(str.maketrans({'\u2eda':'页','\u2ed3':'长','\u2ec5':'见'}))
results=[]
for n in (1,2):
 b=json.loads((root/f'lead-v{n}.json').read_text());r=PdfReader(root/f'lead-v{n}-cdp.pdf');texts=[p.extract_text() for p in r.pages];full=norm(''.join(texts));checks=[]
 def check(k,v):
  if v is not None and v!='':checks.append((k,norm(v) in full))
 for section in ('binding','revision','check'):
  for k,v in b[section].items():
   if isinstance(v,(str,int)):
    if section=='check' and k=='status':v={'completed':'已完成'}[v]
    check(section+'.'+k,v)
 check('note',b['note'])
 for i,s in enumerate(b['summary']):
  for field in ('text','body_label','turn_id'):check(f'summary{i}.{field}',s.get(field))
  for ev in s['evidence']:
   check(f'summary{i}.ev.label',ev['label']);check(f'summary{i}.ev.ref',ev['reference']);check(f'summary{i}.ev.score',ev['score'] if ev['score'] is not None else '缺失')
  for k in s['knowledge_refs']:
   for field,v in [('excerpt',k['entry']['excerpt']['text']),('ref',k['reference']),('sha',k['catalog_sha256']),('corpus',k['corpus_version'])]:check(f'summary{i}.{field}',v)
   for field,v in k['entry']['source'].items():check(f'summary{i}.source.{field}',v)
   for field,v in k['entry']['license'].items():check(f'summary{i}.license.{field}',v)
 for i,item in enumerate(b['items']):
  for k,v in item.items():
   if isinstance(v,str):check(f'item{i}.{k}',v)
 for s in b['limitations']:check('limitation',s)
 result={'version':n,'pages':len(r.pages),'page_text_lengths':[len(t.strip()) for t in texts],'fields':len(checks),'failed':[k for k,v in checks if not v],'pdf_sha256':hashlib.sha256((root/f'lead-v{n}-cdp.pdf').read_bytes()).hexdigest(),'json_sha256':hashlib.sha256((root/f'lead-v{n}.json').read_bytes()).hexdigest(),'method':'Ego CDP, NFKC/whitespace and visually verified 页/长/见 font radical mappings; completed displayed 已完成','e3_null':next(x for x in b['items'] if x['reference']=='E3')['score']['value'] is None}
 results.append(result)
(root/'lead-pdf-verification-final.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n');print(json.dumps(results,ensure_ascii=False))
assert all(not r['failed'] and r['pages']>=2 and all(v>100 for v in r['page_text_lengths']) and r['e3_null'] for r in results)
