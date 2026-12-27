"""Operator-only Linux provisioning for the two GPU adapters. Dry run by default."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import venv

import worker_elenco as worker

MODELOS={
 'scail-2':('zai-org/SCAIL-2','35e21b9e7a1aad096b12feb838f374048969e4ee'),
 'multianimate':('hyc001/MultiAnimate','bdcc71c40e24ac21bec000e60e64ea1dbdf02feb'),
}
BASE='Wan-AI/Wan2.1-I2V-14B-720P'
SCAIL='zai-org/SCAIL-2'
MULTI='N00B0DY/MultiAnimate'
PESOS={SCAIL:'c572a39c7213ee28737d1f380795304e19d9843e',
       BASE:'8823af45fcc58a8aa999a54b04be9abc7d2aac98',
       MULTI:'fbb88ab81f746750265a34101be412ded926987f'}
CHECK='model/1/fsdp2_rank_0000_checkpoint.pt'
GIB=1024**3


def manifesto(motor):
    if motor=='scail-2':
        names=[k[len(worker.SC)+1:] for k in worker.REQUISITOS[motor] if k.startswith(worker.SC+'/')]
        return [(SCAIL,worker.SC,names+[CHECK])]
    names=[k[len(worker.BASE_MULTI):] for k in worker.REQUISITOS[motor] if k.startswith(worker.BASE_MULTI)]
    return [(BASE,worker.BASE_MULTI,names),(MULTI,'checkpoints',[p[len('checkpoints/'):] for p in worker.MULTI])]


def lista(motor):
    for repo,dest,names in manifesto(motor):
        url='https://huggingface.co/api/models/'+repo+'/revision/'+PESOS[repo]+'?blobs=true'
        with urllib.request.urlopen(url,timeout=20) as resp:meta=json.load(resp)
        if meta.get('sha')!=PESOS[repo]:raise RuntimeError('Unexpected revision.')
        files={item['rfilename']:item for item in meta['siblings']}
        for name in names:
            obj=files[name]
            digest=obj.get('lfs',{}).get('sha256')
            if obj['size']>1024**2*32 and not digest:raise RuntimeError('Missing checksum for '+name)
            yield repo,dest,name,obj['size'],digest


def conferir(path,size,digest):
    if path.resolve()!=path or not path.is_file() or path.stat().st_size!=size:return False
    if not digest:return True
    h=hashlib.sha256()
    with path.open('rb') as fp:
        for chunk in iter(lambda:fp.read(8388608),b''):h.update(chunk)
    return h.hexdigest()==digest


def preparar(motor,raiz,instalar=False):
    if not raiz.is_absolute() or raiz.resolve()!=raiz:raise ValueError('Use an absolute local path without symlinks.')
    pasta=raiz/motor
    if pasta.resolve()!=pasta:raise ValueError('Unexpected destination.')
    files=list(lista(motor))
    total=sum(z[3] for z in files)
    existing=sum(s for _,dest,name,s,_ in files if (pasta/dest/name).is_file() and (pasta/dest/name).stat().st_size==s)
    convert=36*GIB if motor=='scail-2' and not (pasta/worker.SC_MODEL).exists() else 0
    livres=shutil.disk_usage(next(p for p in (pasta,*pasta.parents) if p.is_dir())).free
    report=dict(motor=motor,pesos_GiB=round(total/GIB,2),livres_GiB=round(livres/GIB,2),
                baixar_GiB=round((total-existing)/GIB,2),conversao_estimativa_GiB=convert//GIB,
                dispositivo_cuda=Path('/dev/nvidiactl').exists(),revisao=MODELOS[motor][1])
    print(json.dumps(report),flush=True)
    if not instalar:return report
    if not sys.platform.startswith('linux') or not (3,10)<=sys.version_info[:2]<=(3,12):raise RuntimeError('Linux with Python 3.10 to 3.12 required.')
    if total-existing+convert>=livres:raise RuntimeError('Insufficient disk space for weights and conversion.')
    if os.geteuid()==0:raise RuntimeError('Run as the dedicated model owner, never as root.')
    os.umask(0o022)
    repo,rev=MODELOS[motor]
    def run(*args):subprocess.run(list(map(str,args)),cwd=pasta,check=True)
    pasta.mkdir(parents=True,exist_ok=True)
    if pasta.stat().st_uid!=os.geteuid() or pasta.stat().st_mode&0o022:raise RuntimeError('Private model owner required.')
    if not (pasta/'.git').exists():
        if any(pasta.iterdir()):raise RuntimeError('Choose an empty destination.')
        run('git','init','-q')
    if subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=pasta):
        raise RuntimeError('Local edits detected.')
    run('git','fetch','--depth','1','https://github.com/'+repo+'.git',rev)
    run('git','checkout','--detach',rev)
    py=pasta/'.venv/bin/python'
    if not py.exists():venv.create(pasta/'.venv',with_pip=True)
    def pip(*args):run(py,'-m','pip','install','--no-cache-dir',*args)
    pip('wheel','packaging','ninja','huggingface_hub')
    if motor=='multianimate':
        pip('torch==2.5.1','torchvision==0.20.1','torchaudio==2.5.1','--index-url','https://download.pytorch.org/whl/cu121')
    else:pip('torch>=2.4','torchvision')
    run(py,'-c','import torch; print(torch.cuda.get_device_name(0))')
    pip('-r','requirements.txt','--no-build-isolation')
    if motor=='multianimate':pip('--no-deps','-e','.')
    for repo,dest,name,size,digest in files:
        path=pasta/dest/name
        if not conferir(path,size,digest):
            run(py,'-c','from huggingface_hub import hf_hub_download;import sys;hf_hub_download(sys.argv[1],sys.argv[2],revision=sys.argv[3],local_dir=sys.argv[4])',
                repo,name,PESOS[repo],pasta/dest)
            if not conferir(path,size,digest):raise RuntimeError('Check failed for '+name)
    if motor=='scail-2' and not (pasta/worker.SC_MODEL).exists():
        temp=pasta/'checkpoints/scail-new.safetensors'
        run(py,'convert.py','--scail-dir',worker.SC,'--save-path',temp)
        temp.replace(pasta/worker.SC_MODEL)
    missing=[k for k in worker.REQUISITOS[motor] if not (pasta/k).is_file()]
    if missing:raise RuntimeError(str(missing))
    print('Files ready. Check diagnosticar_elenco_neural in the service and render a 17-frame test.')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('motor',choices=MODELOS)
    parser.add_argument('--raiz',type=Path,default=Path('/opt/crossing-modelos'))
    parser.add_argument('--instalar',action='store_true')
    args=parser.parse_args()
    preparar(args.motor,args.raiz,args.instalar)
