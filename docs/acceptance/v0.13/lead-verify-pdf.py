import json,re,unicodedata,hashlib
from pathlib import Path
from pypdf import PdfReader
root=Path('/private/tmp/medical-vision-v13-candidate/docs/acceptance/v0.13')
b=json.loads((root/'v1-report.json').read_text())
r=PdfReader(root/'v1-report-cdp.pdf')
full=''.join(p.extract_text() for p in r.pages)
def norm(value):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',str(value))).translate(str.maketrans({'\u2eda':'页','\u2ed3':'长'}))
checks=[]
for section in ('binding','revision','check'):
    for k,v in b[section].items():
        if isinstance(v,(str,int)) and v is not None:
            if section=='check' and k=='status':
                v={'completed':'已完成'}[v]
            checks.append((section+'.'+k,norm(v) in norm(full)))
checks.append(('note',norm(b['note']) in norm(full)))
for i,s in enumerate(b['summary']):
    for field in ('text','body_label','turn_id'):
        if s.get(field):
            checks.append((f'summary{i}.{field}',norm(s[field]) in norm(full)))
    for k in s['knowledge_refs']:
        for field,v in [('excerpt',k['entry']['excerpt']['text']),('ref',k['reference']),('sha',k['catalog_sha256']),('corpus',k['corpus_version'])]:
            checks.append((f'summary{i}.{field}',norm(v) in norm(full)))
        for field,v in k['entry']['source'].items():
            checks.append((f'summary{i}.source.{field}',norm(v) in norm(full)))
        for field,v in k['entry']['license'].items():
            checks.append((f'summary{i}.license.{field}',norm(v) in norm(full)))
lengths=[len(x.extract_text().strip()) for x in r.pages]
result={'pages':len(r.pages),'page_text_lengths':lengths,'fields':len(checks),'failed':[k for k,v in checks if not v],'text_normalization':'NFKC + whitespace + visually verified PDF font radicals U+2EDA to 页, U+2ED3 to 长; Check completed displayed 已完成','pdf_sha256':hashlib.sha256((root/'v1-report-cdp.pdf').read_bytes()).hexdigest(),'json_sha256':hashlib.sha256((root/'v1-report.json').read_bytes()).hexdigest(),'visual_review':'all eight pages inspected; no blank tail, clipped text or overlap; some summary headers continue on following page','scope':'Dev CDP artifact only, not native save/cancel; not all raw JSON metadata is printed'}
Path('/private/tmp/vision-v13-lead-pdf-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
assert len(r.pages)>=2 and all(x>100 for x in lengths)
assert not result['failed'],result['failed']
print(json.dumps(result,ensure_ascii=False))
