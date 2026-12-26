"""Offline conversion of the upstream Real-ESRGAN AnimeVideo-v3 release.
The caller supplies the weights and an administrator-controlled model folder.
"""
from pathlib import Path
import hashlib
import io
import sys

WEIGHTS_SHA256='b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d'


def convert(source,folder):
    import torch
    from torch import nn
    import onnx

    if source.stat().st_size>5000000:
        raise ValueError('Unexpected weight size.')
    data=source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=WEIGHTS_SHA256:
        raise ValueError('Use the original realesr-animevideov3.pth from v0.2.5.0.')
    class Compact(nn.Module):
        def __init__(self):
            super().__init__()
            blocks=[]
            for i in range(17):
                blocks.extend([nn.Conv2d(64 if i else 3,64,3,padding=1),nn.PReLU(64)])
            self.body=nn.Sequential(*blocks,nn.Conv2d(64,48,3,padding=1))

        def forward(self,x):
            residual=nn.functional.pixel_shuffle(self.body(x),4)
            return residual+nn.functional.interpolate(x,scale_factor=4,mode='nearest')

    net=Compact().eval()
    params=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    net.load_state_dict(params['params_ema'] if 'params_ema' in params else params['params'],strict=True)
    stream=io.BytesIO()
    torch.set_num_threads(2)
    with torch.no_grad():
        torch.onnx.export(net,torch.zeros(1,3,32,32),stream,opset_version=17,dynamo=False,
                          input_names=['rgb'],output_names=['sr'],
                          dynamic_axes={'rgb':{2:'h',3:'w'},'sr':{2:'H',3:'W'}})
    blob=stream.getvalue()
    onnx.checker.check_model(onnx.load_from_string(blob))
    folder.mkdir(exist_ok=True,parents=True)
    out=folder/'animevideov3.onnx'
    digest=hashlib.sha256(blob).hexdigest()
    with out.open('xb') as dest:
        dest.write(blob)
    with out.with_suffix('.sha256').open('x',encoding='ascii') as dest:
        dest.write(digest+'\n')
    print(digest)


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('Usage: python -I animevideo.py realesr-animevideov3.pth MODELS')
    convert(Path(sys.argv[1]),Path(sys.argv[2]))
