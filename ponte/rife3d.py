"""Optional RIFE adapter. An operator supplies a trusted, self-contained ONNX export."""
import hashlib
import importlib.util
import os
from pathlib import Path
import numpy as np


def _path():
    name=os.getenv('CROSSING_RIFE_ONNX','')
    digest=os.getenv('CROSSING_RIFE_SHA256','').lower()
    if not name and not digest:
        # Optional operator-installed export. Never search the user's media directory.
        p=Path(__file__).resolve().parents[1]/'modelos'/'rife49.onnx'
        digest='76e4cef9ab42fa7dd4e8f6e4aba47462051e3faa969e4bca6479784fbab0ac6f'
    else:
        p=Path(name)
    if (not p.is_absolute() or p.suffix.lower()!='.onnx' or p.resolve()!=p or not p.is_file()
            or not 0<p.stat().st_size<=1024**3 or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest)):
        raise ValueError('Configure CROSSING_RIFE_ONNX com caminho absoluto de confiança e CROSSING_RIFE_SHA256.')
    return p,digest


def estado():
    try:
        _path()
        if not importlib.util.find_spec('onnxruntime'):raise ValueError('ONNX Runtime ausente.')
        return dict(configurado=True,nota='Hash, formato e inferência são verificados ao executar.')
    except (ValueError,OSError,RuntimeError) as exc:
        return dict(configurado=False,nota=str(exc))


def carregar():
    path,digest=_path()
    import onnxruntime as ort
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Hash do modelo RIFE divergente.')
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=4
    providers=[p for p in ('CUDAExecutionProvider','ROCMExecutionProvider','CPUExecutionProvider')
               if p in ort.get_available_providers()]
    return Modelo(ort.InferenceSession(raw,sess_options=opts,providers=providers))


class Modelo:
    def __init__(self,session):
        self.session=session
        self.inputs=session.get_inputs()
        out=session.get_outputs()
        if (len(self.inputs) not in (2,3) or len(out)!=1 or
            any(x.type!='tensor(float)' for x in [*self.inputs,*out]) or
            any(len(x.shape)!=4 or x.shape[1]!=3 for x in self.inputs[:2]) or
            len(out[0].shape)!=4 or
            any(isinstance(n,int) and n!=expected for n,expected in zip(out[0].shape,(1,3)))):
            raise ValueError('RIFE requer dois tensores RGB NCHW, tempo opcional e uma saída RGB float32.')
        self.meio=len(self.inputs)==2

    def quadro(self,a,b,u):
        if not 0<u<1:return a if u<=0 else b
        h,w=a.shape[:2]
        H,W=((n+31)//32*32 for n in (h,w))
        def rgb(frame):
            im=np.pad(frame[:,:,::-1],((0,H-h),(0,W-w),(0,0)),mode='edge')
            return np.ascontiguousarray(im.transpose(2,0,1)[None],np.float32)/255
        inputs={key.name:rgb(frame) for key,frame in zip(self.inputs,(a,b))}
        if not self.meio:
            key=self.inputs[2]
            if len(key.shape)>4:raise ValueError('Formato de tempo incompatível.')
            shape=tuple((d if isinstance(d,int) else ([1,1,H,W][i] if len(key.shape)==4 else 1))
                        for i,d in enumerate(key.shape))
            if any(x<1 or x>max(W,H) for x in shape) or np.prod(shape)>H*W:
                raise ValueError('Dimensões inválidas para o tempo de interpolação.')
            inputs[key.name]=np.full(shape,u,dtype=np.float32)
        elif abs(u-.5)>1e-4:
            raise ValueError('Este modelo RIFE sem entrada de tempo requer o dobro dos fps de origem.')
        out=self.session.run(None,inputs)[0]
        if out.shape!=(1,3,H,W) or out.dtype!=np.float32 or not np.isfinite(out).all():
            raise ValueError('Saída do modelo RIFE incompatível com o vídeo.')
        return np.clip(np.rint(out[0,::-1,:h,:w].transpose(1,2,0)*255),0,255).astype(np.uint8)
