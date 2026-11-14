"""Local synthetic checkpoint test, never opens candidate weights or patient images."""
import tempfile, time, resource, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/probes/v00"))
from pathlib import Path
import torch
from model_probe import Model, LABELS, PHANTOM, preprocess, validate_checkpoint

torch.manual_seed(42)
contract={'architecture_id':'five_label_cnn_v2','input_shape':[1,224,224],'labels':LABELS}
source=Model().eval(); target=Model().eval()
payload={'format_version':1,'metadata':dict(contract),'state_dict':source.state_dict()}
with tempfile.TemporaryDirectory(prefix='vision-v00-') as tmp:
    file=Path(tmp)/'synthetic.pt'; torch.save(payload,file)
    loaded=torch.load(file,weights_only=True,map_location='cpu')
    validate_checkpoint(loaded,target,contract)
    bads=[dict(loaded,format_version=2),dict(loaded,metadata=dict(contract,labels=list(reversed(LABELS))))]
    state=dict(loaded['state_dict']); state.pop(next(iter(state))); bads.append(dict(loaded,state_dict=state))
    state=dict(loaded['state_dict']); key='classifier.1.weight'; state[key]=state[key][:1]; bads.append(dict(loaded,state_dict=state))
    state=dict(loaded['state_dict']); state[key]=state[key].double(); bads.append(dict(loaded,state_dict=state))
    state=dict(loaded['state_dict']); state[key]=state[key].clone(); state[key][0,0]=float('nan'); bads.append(dict(loaded,state_dict=state))
    for bad in bads:
        try: validate_checkpoint(bad,Model(),contract)
        except ValueError: pass
        else: raise AssertionError('invalid checkpoint accepted')
    corrupt=Path(tmp)/'corrupt.png'; corrupt.write_bytes(b'not an image')
    try: preprocess(corrupt)
    except (OSError,ValueError): pass
    else: raise AssertionError('corrupt image accepted')
    x=preprocess(PHANTOM); times=[]; outputs=[]
    with torch.inference_mode():
        for _ in range(2):
            t=time.perf_counter(); outputs.append(torch.sigmoid(target(x))); times.append(time.perf_counter()-t)
    a,b=outputs; delta=(a-b).abs().max().item()
    assert tuple(a.shape)==(1,5) and torch.isfinite(a).all() and ((a>=0)&(a<=1)).all() and delta<=1e-6
    print({'synthetic_checkpoint':'PASS','version_metadata_missing_key_shape_dtype_nonfinite':'PASS','corrupt_image':'PASS','shape':list(a.shape),'range':[a.min().item(),a.max().item()],'max_delta':delta,'seconds':times,'max_rss_bytes_macos':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'torch':torch.__version__})
