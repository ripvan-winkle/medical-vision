"""Separate local CPU worker with pinned model and verified image bytes."""
import argparse
import hashlib
import io
import json
import re
from pathlib import Path

import torch
from PIL import Image, ImageOps
from torch import nn

MANIFEST_SHA = '977fd45c190a68b62e5d8cdb3c8772096df2cca87910f8e83916327cba551ebd'
WEIGHTS_SHA = '5784895c0c5f4bb15e73929e6b45d75ba0a48ceca5c106624c7babdcff1acfe4'
SAMPLE_SHA = 'b33dee926ed7fddce24ff8c215cf12c33da9e771687b0186d0fe23de14daf0d3'
ENGLISH_LABELS = ['Atelectasis', 'Cardiomegaly', 'Effusion', 'Pneumothorax', 'Mass']


class Block(nn.Module):
    def __init__(self,a,b,stride=1):
        super().__init__()
        self.main=nn.Sequential(nn.Conv2d(a,b,3,stride=stride,padding=1,bias=False),nn.BatchNorm2d(b),nn.ReLU(inplace=True),nn.Conv2d(b,b,3,padding=1,bias=False),nn.BatchNorm2d(b))
        self.skip=nn.Identity() if a==b and stride==1 else nn.Sequential(nn.Conv2d(a,b,1,stride=stride,bias=False),nn.BatchNorm2d(b))
        self.activation=nn.ReLU(inplace=True)
    def forward(self,x):return self.activation(self.main(x)+self.skip(x))


class Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.stem=nn.Sequential(nn.Conv2d(1,32,7,stride=2,padding=3,bias=False),nn.BatchNorm2d(32),nn.ReLU(inplace=True),nn.MaxPool2d(3,stride=2,padding=1))
        self.features=nn.Sequential(Block(32,32),Block(32,64,2),Block(64,64),Block(64,128,2),Block(128,128),Block(128,256,2),Block(256,256),nn.AdaptiveAvgPool2d((1,1)))
        self.classifier=nn.Sequential(nn.Dropout(.2),nn.Linear(256,5))
    def forward(self,x):return self.classifier(self.features(self.stem(x)).flatten(1))


def read_pinned(path,expected):
    if not path.is_absolute() or path.resolve()!=path or not path.is_file():raise ValueError('invalid file')
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('digest mismatch')
    return data


def run_cv(manifest_path,weights_path,image_path,manifest_sha,weights_sha,image_sha):
    manifest_bytes=read_pinned(manifest_path,manifest_sha)
    weights_bytes=read_pinned(weights_path,weights_sha)
    image_bytes=read_pinned(image_path,image_sha)
    manifest=json.loads(manifest_bytes)
    if (manifest.get('architecture_id')!='five_label_cnn_v2' or manifest.get('labels')!=ENGLISH_LABELS or manifest.get('input_shape')!=[1,224,224] or manifest.get('weights_sha256')!=weights_sha or manifest.get('preprocessing_config')!={'mode':'grayscale','normalization':'divide-by-255','resize_to':[224,224]}):raise ValueError('manifest mismatch')
    with Image.open(io.BytesIO(image_bytes)) as image:image.verify()
    with Image.open(io.BytesIO(image_bytes)) as image:
        pixels=list(ImageOps.exif_transpose(image).convert('L').resize((224,224),Image.Resampling.BILINEAR).getdata())
    payload=torch.load(io.BytesIO(weights_bytes),weights_only=True,map_location='cpu')
    if not isinstance(payload,dict) or set(payload)!={'format_version','state_dict','metadata'} or type(payload['format_version']) is not int or payload['format_version']!=1:raise ValueError('checkpoint envelope')
    model=Model().cpu().eval();meta=payload['metadata'];state=payload['state_dict']
    if not isinstance(meta,dict) or not isinstance(state,dict) or any(meta.get(k)!=manifest.get(k) for k in ('architecture_id','input_shape','labels')):raise ValueError('checkpoint metadata')
    expected=model.state_dict()
    if set(state)!=set(expected):raise ValueError('checkpoint keys')
    for k,v in state.items():
        if not isinstance(v,torch.Tensor) or v.shape!=expected[k].shape or v.dtype!=expected[k].dtype:raise ValueError('checkpoint tensor')
        if (v.is_floating_point() or v.is_complex()) and not bool(torch.isfinite(v).all()):raise ValueError('nonfinite tensor')
    model.load_state_dict(state,strict=True)
    tensor=torch.tensor(pixels,dtype=torch.float32).reshape(1,1,224,224)/255.0
    with torch.inference_mode():out=torch.sigmoid(model(tensor))
    if tuple(out.shape)!=(1,5) or not bool(torch.isfinite(out).all()) or not bool(((out>=0)&(out<=1)).all()):raise ValueError('invalid output')
    return {'scores':[float(v) for v in out[0]],'model':'v0.15-five-label-cnn-v2','preprocessing':'grayscale-bilinear-224-div255-v1'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True,type=Path);p.add_argument('--weights',required=True,type=Path);p.add_argument('--image',required=True,type=Path)
    # The application passes the server-side confirmed record's saved digest.
    # Omission preserves the original sample-1-only direct probe behavior.
    p.add_argument('--image-sha256',default=SAMPLE_SHA)
    a=p.parse_args()
    if not re.fullmatch(r'[0-9a-f]{64}',a.image_sha256):p.error('invalid image digest')
    out=run_cv(a.manifest,a.weights,a.image,MANIFEST_SHA,WEIGHTS_SHA,a.image_sha256);print(json.dumps(out,ensure_ascii=False))


if __name__=='__main__':main()
