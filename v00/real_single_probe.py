"""Restricted NIH single-image local engineering probe; no arbitrary input paths."""
import hashlib, json, math, resource, time
from pathlib import Path
import torch
from model_probe import Model, LABELS, MANIFEST_SHA, WEIGHTS_SHA, digest, preprocess, validate_checkpoint

image=Path('/Users/winkle/project/medical_ai/medical-imaging-data/raw/nih-cxr14/00012188_000.png')
expected='fd08e6475f2fbf1060c75a68917169259b20e2e49022cdbb7ec5696e5a185be6'
root=Path('/Users/winkle/project/medical_ai/medical-imaging-data/runs/v015-final-20261012-001-output')
manifest_path=root/'final.manifest.json'; weights=root/'final.weights.pt'
if image.resolve()!=image or not image.is_file() or digest(image)!=expected: raise ValueError('Input identity mismatch')
if digest(manifest_path)!=MANIFEST_SHA or digest(weights)!=WEIGHTS_SHA: raise ValueError('Model identity mismatch')
manifest=json.loads(manifest_path.read_text())
if manifest.get('labels')!=LABELS or manifest.get('architecture_id')!='five_label_cnn_v2' or manifest.get('input_shape')!=[1,224,224] or manifest.get('weights_sha256')!=WEIGHTS_SHA or manifest.get('preprocessing_config')!={'mode':'grayscale','normalization':'divide-by-255','resize_to':[224,224]}: raise ValueError('Manifest mismatch')
model=Model().cpu().eval(); validate_checkpoint(torch.load(weights,weights_only=True,map_location='cpu'),model,manifest)
x=preprocess(image); times=[]; results=[]
with torch.inference_mode():
 for _ in range(2):
  t=time.perf_counter();results.append(torch.sigmoid(model(x)));times.append(time.perf_counter()-t)
a,b=results;delta=(a-b).abs().max().item()
if tuple(a.shape)!=(1,5) or not bool(torch.isfinite(a).all()) or not bool(((a>=0)&(a<=1)).all()) or not math.isfinite(delta) or delta>1e-6: raise ValueError('Invalid output')
print(json.dumps({'input_sha256':expected,'shape':list(a.shape),'range':[float(a.min()),float(a.max())],'max_delta':delta,'seconds':times,'max_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'device':'cpu','torch':torch.__version__,'note':'research scores, not medical evaluation'}))
