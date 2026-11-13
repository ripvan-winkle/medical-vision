"""Isolated research smoke probe; only the project synthetic phantom is permitted."""
import argparse
import hashlib
import json
import math
import resource
import time
from pathlib import Path

WEIGHTS_SHA = '5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4'
PHANTOM_SHA = '55428546044ab6642c71127e5d5a5cbbbc6735109e0b5d16cd3b5ee34566a79b'
MANIFEST_SHA = '977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd'
LABELS = ['Atelectasis', 'Cardiomegaly', 'Effusion', 'Pneumothorax', 'Mass']
PHANTOM = Path(__file__).resolve().parents[2] / 'docs/prototype/assets/phantom-2.png'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

import torch
from torch import nn
from PIL import Image, ImageOps

class Block(nn.Module):
    def __init__(self, a, b, stride=1):
        super().__init__()
        self.main = nn.Sequential(nn.Conv2d(a,b,3,stride=stride,padding=1,bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True), nn.Conv2d(b,b,3,padding=1,bias=False), nn.BatchNorm2d(b))
        self.skip = nn.Identity() if a == b and stride == 1 else nn.Sequential(nn.Conv2d(a,b,1,stride=stride,bias=False),nn.BatchNorm2d(b))
        self.activation = nn.ReLU(inplace=True)
    def forward(self,x): return self.activation(self.main(x)+self.skip(x))
class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.stem=nn.Sequential(nn.Conv2d(1,32,7,stride=2,padding=3,bias=False),nn.BatchNorm2d(32),nn.ReLU(inplace=True),nn.MaxPool2d(3,stride=2,padding=1))
        self.features=nn.Sequential(Block(32,32),Block(32,64,2),Block(64,64),Block(64,128,2),Block(128,128),Block(128,256,2),Block(256,256),nn.AdaptiveAvgPool2d((1,1)))
        self.classifier=nn.Sequential(nn.Dropout(.2),nn.Linear(256,5))
    def forward(self,x): return self.classifier(self.features(self.stem(x)).flatten(1))

def validate_checkpoint(payload, model, manifest):
    if not isinstance(payload, dict) or set(payload) != {"format_version", "state_dict", "metadata"} or type(payload["format_version"]) is not int or payload["format_version"] != 1:
        raise ValueError("Unsupported checkpoint envelope")
    metadata, state = payload["metadata"], payload["state_dict"]
    if not isinstance(metadata, dict) or not isinstance(state, dict):
        raise ValueError("Invalid checkpoint fields")
    for key in ("architecture_id", "input_shape", "labels"):
        if metadata.get(key) != manifest.get(key): raise ValueError("Metadata mismatch: " + key)
    expected = model.state_dict()
    if set(state) != set(expected): raise ValueError("Unexpected state keys")
    for k,v in state.items():
        if not isinstance(v,torch.Tensor) or v.shape != expected[k].shape or v.dtype != expected[k].dtype: raise ValueError("Unexpected tensor: " + k)
        if (v.is_floating_point() or v.is_complex()) and not bool(torch.isfinite(v).all()): raise ValueError("Nonfinite weight: " + k)
    model.load_state_dict(state,strict=True)

def preprocess(path):
    with Image.open(path) as img: img.verify()
    with Image.open(path) as img:
        pixels=list(ImageOps.exif_transpose(img).convert("L").resize((224,224),Image.Resampling.BILINEAR).getdata())
    return torch.tensor(pixels,dtype=torch.float32).reshape(1,1,224,224)/255.0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--weights', required=True, type=Path)
    parser.add_argument('--license-confirmed', action='store_true', help='Only after documented authorization of this specific model use')
    args = parser.parse_args()
    if not args.license_confirmed:
        raise ValueError('Model use permission not confirmed; refusing weight loading')
    if digest(args.manifest) != MANIFEST_SHA or digest(args.weights) != WEIGHTS_SHA:
        raise ValueError('Manifest or weights SHA-256 mismatch')
    manifest = json.loads(args.manifest.read_text())
    if (manifest.get('architecture_id') != 'five_label_cnn_v2' or manifest.get('labels') != LABELS
        or manifest.get('input_shape') != [1, 224, 224] or manifest.get('weights_sha256') != WEIGHTS_SHA
        or manifest.get('preprocessing_config') != {'mode':'grayscale','normalization':'divide-by-255','resize_to':[224,224]}):
        raise ValueError('Unexpected model contract')
    if digest(PHANTOM) != PHANTOM_SHA:
        raise ValueError('Synthetic input SHA-256 mismatch')
    model=Model().cpu().eval()
    payload=torch.load(args.weights,weights_only=True,map_location='cpu')
    validate_checkpoint(payload, model, manifest)
    x=preprocess(PHANTOM)
    times=[]; outputs=[]
    with torch.inference_mode():
        for _ in range(2):
            t=time.perf_counter(); outputs.append(torch.sigmoid(model(x))); times.append(time.perf_counter()-t)
    first,second=outputs
    if tuple(first.shape)!=(1,5) or not bool(torch.isfinite(first).all()) or not bool(((first>=0)&(first<=1)).all()): raise ValueError('Invalid output')
    delta=float(torch.max(torch.abs(first-second)))
    if not math.isfinite(delta) or delta>1e-6: raise ValueError('Output repeatability failed')
    print(json.dumps({'device':'cpu','torch':torch.__version__,'input':'synthetic phantom-2','input_sha256':digest(PHANTOM),'shape':list(first.shape),'range':[float(first.min()),float(first.max())],'max_repeat_delta':delta,'tolerance':1e-6,'seconds':times,'max_rss_platform_units':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'note':'Uncalibrated research scores; not diagnosis or disease probabilities.'},ensure_ascii=False))
if __name__ == '__main__': main()
