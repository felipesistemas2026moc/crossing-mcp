"""Redesenho por quadro. O vídeo e o áudio permanecem na biblioteca do Crossing."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from fractions import Fraction
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import tempfile
import time

import cv2 as cv
import httpx
import numpy as np
from PIL import Image

import acabamento_acao
import filme as f
import midia
import neural
import wan


MIB = 1024**2
MAX_FRAMES = 1800 * 120
MAX_PNG = 40 * MIB
VERSAO = 1
PADRAO = dict(motor='comfyui',texto='',negativo='',forca=.46,coerencia=.55,contorno=.75,semente=42,
              passos=24,cfg=6.5,cortes=None,horas=12.,retomar=True)
METODOS = ('inicio','manual','corte','oclusao','fluxo','pausa','independente')
TIPO_ARQUIVO = re.compile(r'[A-Za-z0-9][A-Za-z0-9_(). -]{0,128}\.safetensors')


def _exigir(ok, mensagem):
    if not ok:
        raise ValueError(mensagem)


def _numero(x, minimo, maximo, campo):
    _exigir(type(x) in (float,int) and minimo<=x<=maximo,
            f'{campo} deve ficar entre {minimo} e {maximo}.')
    return float(x)


def _config(op):
    _exigir(isinstance(op,dict) and set(op)<=set(PADRAO)|{'video','texto'},
            'Parâmetros de redesenho inválidos.')
    d=PADRAO|op
    _exigir(d['motor'] in ('comfyui','estilo_onnx'),'Use motor comfyui ou estilo_onnx.')
    _exigir(isinstance(d.get('video'),str) and 0<len(d['video'])<=220,
            'Informe o MP4 da biblioteca.')
    for campo,teto in [('texto',3000),('negativo',1600)]:
        valor=d.get(campo)
        _exigir(isinstance(valor,str) and len(valor)<=teto and
                not re.search(r'[/\\\x00]|(?:https?|file|data):',valor,re.I),
                'Use descrições sem endereços nem caminhos de arquivos.')
        d[campo]=valor.strip()
    _exigir(d['texto'] or d['motor']=='estilo_onnx','Descreva a aparência desejada.')
    for nome,minimo,maximo in [('forca',.01,1),('coerencia',0,1),('contorno',0,2),
                                ('cfg',1,20),('horas',.01,720)]:
        d[nome]=_numero(d[nome],minimo,maximo,nome)
    _exigir(type(d['semente']) is int and 0<=d['semente']<2**63,'Semente inválida.')
    _exigir(type(d['passos']) is int and 1<=d['passos']<=150,'Use entre 1 e 150 passos.')
    _exigir(type(d['retomar']) is bool,'Informe retomar como verdadeiro ou falso.')
    cortes=d['cortes'] if d['cortes'] is not None else []
    _exigir(isinstance(cortes,list) and len(cortes)<=1800,'Informe até 1800 cortes em segundos.')
    d['cortes']=sorted(set(_numero(v,0,1800,'Corte') for v in cortes))
    if d['motor']=='estilo_onnx':
        d.update(contorno=0.,texto='',negativo='',semente=0,passos=1,cfg=1.)
    return d


def _modelo():
    nome=os.environ.get('CROSSING_REDRAW_CHECKPOINT','v1-5-pruned-emaonly.safetensors')
    _exigir(TIPO_ARQUIVO.fullmatch(nome) and '..' not in nome,
            'CROSSING_REDRAW_CHECKPOINT deve ser o nome local de um checkpoint .safetensors.')
    return nome


CONTROLE='control_v11p_sd15_canny_fp16.safetensors'


def _estilo_local():
    nome=os.environ.get('CROSSING_STYLE_ONNX','mosaic-9.onnx')
    _exigir(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,119}\.onnx',nome),
            'CROSSING_STYLE_ONNX deve conter apenas o nome de um modelo .onnx.')
    raiz=Path(os.getenv('TRAVESSIA_MODELS') or Path(__file__).resolve().parents[1]/'modelos')
    try:
        raiz=raiz.resolve(strict=True)/'estilo'
        _local(raiz,True)
        arquivo=raiz/nome
        _exigir(0<_local(arquivo).st_size<=64*MIB,'O modelo de estilo deve ter até 64 MiB.')
        # A sessão recebe os mesmos bytes que identificam os quadros em cache.
        with arquivo.open('rb') as fp:
            dados=fp.read(64*MIB+1)
        _exigir(0<len(dados)<=64*MIB,'Tamanho de modelo de estilo inválido.')
        return nome,dados
    except (OSError,RuntimeError) as exc:
        raise ValueError(f'Instale o arquivo {nome} na pasta de modelos estilo/.') from exc


def _sessao_estilo(dados):
    try:
        import onnxruntime as ort
    except (ImportError,OSError) as exc:
        raise ValueError('O motor estilo_onnx exige ONNX Runtime com suporte a CPU.') from exc
    try:
        opt=ort.SessionOptions()
        opt.intra_op_num_threads=min(4,os.cpu_count() or 1)
        opt.inter_op_num_threads=1
        opt.log_severity_level=3
        sessao=ort.InferenceSession(dados,sess_options=opt,providers=['CPUExecutionProvider'])
        entradas,saidas=sessao.get_inputs(),sessao.get_outputs()
        if len(entradas)!=1 or len(saidas)!=1:
            raise ValueError()
        for porta in (entradas[0],saidas[0]):
            if porta.type!='tensor(float)' or len(porta.shape)!=4:
                raise ValueError()
        forma=entradas[0].shape
        if any(isinstance(v,int) and v!=alvo for v,alvo in zip(forma,(1,3))):
            raise ValueError()
        fixo=None
        if any(isinstance(v,int) and v>0 for v in forma[2:]):
            if forma[2]!=forma[3] or not 64<=forma[2]<=1024 or forma[2]%4:
                raise ValueError()
            fixo=forma[2]
        return sessao,entradas[0].name,saidas[0].name,fixo
    except Exception as exc:
        raise ValueError('Use um modelo Fast Neural Style ONNX compatível com RGB float32 NCHW.') from exc


def _inferir(motor,imagem):
    sessao,entrada,saida,_=motor
    # Fast Neural Style usa RGB float32 [0,255] no formato 1 x 3 x H x W.
    tensor=np.ascontiguousarray(imagem[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)
    try:
        resultado=sessao.run([saida],{entrada:tensor})[0]
    except Exception as exc:
        raise ValueError('Falha na inferência de estilo ONNX. Confira o modelo, a resolução e a RAM.') from exc
    _exigir(isinstance(resultado,np.ndarray) and resultado.shape==tensor.shape and
            resultado.dtype==np.float32 and np.isfinite(resultado).all(),
            'O modelo de estilo devolveu pixels ou dimensões incompatíveis.')
    return np.clip(resultado[0,::-1].transpose(1,2,0),0,255)


def _blocos(motor,imagem,lado,controlar):
    """O Mosaic-9 declara 224². Sobreposição gradual evita emendas duras."""
    h,w=imagem.shape[:2]
    margem=lado//14
    centro=lado-2*margem
    passo=centro-2*margem
    def eixo(n):
        # Centraliza os quadros pequenos sem comprimir nem esticar o desenho.
        ini=margem+max(0,centro-n)//2
        fim=max(margem,lado-n-ini)
        ultimo=n+ini+fim-lado
        pos=np.linspace(0,ultimo,1+(ultimo+passo-1)//passo).round().astype(int)
        return ini,fim,pos
    esq,dir_,xs=eixo(w)
    topo,baixo,ys=eixo(h)
    pad=cv.copyMakeBorder(imagem,topo,baixo,esq,dir_,cv.BORDER_REFLECT_101)
    borda=np.arange(lado,dtype=np.float32)
    fase=np.clip(np.minimum(borda,borda[::-1])/(3*margem),0.,1.)
    curva=np.sin(fase*(np.pi/2))**2
    peso=np.outer(curva,curva)
    cor=np.zeros(pad.shape,dtype=np.float32)
    total=np.zeros(pad.shape[:2],dtype=np.float32)
    for y in ys:
        for x in xs:
            controlar()
            s=np.s_[y:y+lado,x:x+lado]
            cor[s]+=_inferir(motor,pad[s])*peso[:,:,None]
            total[s]+=peso
    area=np.s_[topo:topo+h,esq:esq+w]
    return cor[area]/total[area][:,:,None]


def _estilizar(motor,ref,original,forca,controlar=lambda:None):
    h,w=ref.shape[:2]
    imagem=cv.copyMakeBorder(ref,0,(-h)%4,0,(-w)%4,cv.BORDER_REFLECT_101)
    lado=motor[3]
    rgb=_blocos(motor,imagem,lado,controlar) if lado else _inferir(motor,imagem)
    bgr=np.ascontiguousarray(np.rint(rgb[:h,:w]),dtype=np.uint8)
    return cv.addWeighted(original,1.-forca,bgr,forca,0.)


def diagnostico_onnx()->dict:
    """Confirma o contrato da CPU com uma inferência local pequena, sem mídia privada."""
    try:
        nome,dados=_estilo_local()
        motor=_sessao_estilo(dados)
        exemplo=np.zeros((64,72,3),dtype=np.uint8)
        exemplo[10:35,20:42]=(41,80,219)
        _estilizar(motor,exemplo,exemplo,1.)
        return dict(disponivel=True,motor='estilo_onnx',modelo=nome,ausentes=[],
                    transporte='CPU local',sha256=hashlib.sha256(dados).hexdigest())
    except ValueError as exc:
        return dict(disponivel=False,motor='estilo_onnx',ausentes=[str(exc)])


def _grafo(d,modelo,ref,aresta,semente):
    """VAEEncode conserva a geometria do quadro de referência no espaço latente."""
    no=neural._n
    g={
        '1':no('CheckpointLoaderSimple',ckpt_name=modelo),
        '2':no('LoadImage',image=ref),
        '3':no('VAEEncode',pixels=['2',0],vae=['1',2]),
        '4':no('CLIPTextEncode',clip=['1',1],text=d['texto']),
        '5':no('CLIPTextEncode',clip=['1',1],text=d['negativo']),
        '6':no('KSampler',model=['1',0],positive=['4',0],negative=['5',0],
               latent_image=['3',0],seed=semente,steps=d['passos'],cfg=d['cfg'],
               sampler_name='euler',scheduler='normal',denoise=d['forca']),
        '7':no('VAEDecode',samples=['6',0],vae=['1',2]),
        '8':no('PreviewImage',images=['7',0]),
    }
    if d['contorno']:
        g['9']=no('LoadImage',image=aresta)
        g['10']=no('ControlNetLoader',control_net_name=CONTROLE)
        g['11']=no('ControlNetApplyAdvanced',positive=['4',0],negative=['5',0],
                    control_net=['10',0],image=['9',0],strength=d['contorno'],
                    start_percent=0.,end_percent=1.)
        g['6']['inputs'].update(positive=['11',0],negative=['11',1])
    return g


def _recursos(http,modelo,contorno):
    g=_grafo(PADRAO|dict(texto='',contorno=contorno),modelo,'','',0)
    info=neural._json(http,'/object_info',limite=48*MIB,timeout=20)
    faltam=set()
    for no in g.values():
        cls=no['class_type']
        dados=info.get(cls)
        if not dados or dados.get('api_node'):
            faltam.add(cls)
            continue
        esquema=dados['input']
        obrigatorios=esquema.get('required',{})
        entradas=obrigatorios|esquema.get('optional',{})
        for chave in set(obrigatorios)-set(no['inputs']):
            faltam.add(cls+'.'+chave)
        for chave,valor in no['inputs'].items():
            if chave not in entradas:
                faltam.add(cls+'.'+chave)
            elif chave in ('ckpt_name','control_net_name'):
                if valor not in (neural._opcoes(entradas[chave]) or []):
                    faltam.add(valor)
            elif chave in ('sampler_name','scheduler'):
                opcoes=neural._opcoes(entradas[chave])
                if opcoes is not None and valor not in opcoes:
                    faltam.add(cls+'.'+chave)
    transporte='ComfyUI via socket Unix' if 'CROSSING_COMFY_SOCKET' in os.environ else 'ComfyUI em loopback'
    return dict(disponivel=not faltam,ausentes=sorted(faltam),modelo=modelo,
                controlnet=CONTROLE if contorno else None,transporte=transporte)


def diagnostico(contorno:float=.75)->dict:
    """Diagnóstico por nós e pesos. Funciona também com o ComfyUI em CPU."""
    valor=_numero(contorno,0,2,'contorno')
    modelo=_modelo()
    try:
        with wan.cliente() as http:
            return _recursos(http,modelo,valor)
    except (httpx.HTTPError,ValueError,KeyError,TypeError,AttributeError,RecursionError):
        return dict(disponivel=False,modelo=modelo,controlnet=CONTROLE if valor else None,
                    ausentes=['ComfyUI local inacessível ou resposta incompatível.'])


def _fonte(d):
    path=f.recurso(d['video'],('.mp4',))
    with path.open('rb') as fp:
        _exigir(fp.read(12)[4:8]==b'ftyp','Use um contêiner MP4.')
    info=midia.sondar(path)
    w,h=info['largura'],info['altura']
    _exigir(0<info['duracao']<=1800.05 and w*h<=3840*2160 and 64<=min(w,h)
            and max(w,h)<=4096 and not (w%2 or h%2),
            'Use MP4 de até 30 minutos com dimensões pares entre 64 pixels e UHD.')
    _exigir(all(s<info['duracao'] for s in d['cortes']),'Corte fora do vídeo.')
    return path,info


def conferir(op:dict):
    """Validação inicial para a ferramenta MCP, sem enviar mídia ao motor."""
    return _fonte(_config(op))


def _relogio(path,info,controlar):
    """Lê PTS dos pacotes de imagem, sem depender da duração da trilha sonora."""
    controlar()
    cmd=midia.BASE+midia.entrada(path)+['-map','0:V:0','-c:v','copy',
          '-frames:v',str(MAX_FRAMES+1),'-fs',str(48*MIB),'-f','framecrc','pipe:1']
    r=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     timeout=90+path.stat().st_size//(12*MIB),creationflags=midia.FLAGS)
    controlar()
    dados=r.stdout
    base=re.search(rb'^#tb 0:\s*(\d+)/(\d+)',dados,re.M)
    tam=re.search(rb'^#dimensions 0:\s*(\d+)x(\d+)',dados,re.M)
    _exigir(not r.returncode and len(dados)<48*MIB and base and int(base[2])
            and tam and (int(tam[1]),int(tam[2]))==(info['largura'],info['altura']),
            'Não consegui confirmar a resolução e a cadência do vídeo.')
    unidade=Fraction(int(base[1]),int(base[2]))
    pares=[]
    for linha in dados.splitlines():
        if linha.startswith(b'0,'):
            p=linha.split(b',',4)
            pares.append((int(p[2]),int(p[3])))
    pares.sort()
    n=len(pares)
    _exigir(unidade>0 and 1<=n<=MAX_FRAMES and pares[-1][1]>0,'Vídeo sem quadros válidos.')
    duracao=(sum(pares[-1])-pares[0][0])*unidade
    fps=(n/duracao).limit_denominator(100000)
    _exigir(1<=fps<=120 and duracao<=1800 and abs(pares[0][0]*unidade)<.05,
            'Use vídeo com início em zero e cadência de 1 a 120 fps.')
    erro=max(abs(float((pts-pares[0][0])*unidade*fps)-i) for i,(pts,_) in enumerate(pares))
    _exigir(erro<.12,'Converta o MP4 para cadência constante antes do redesenho.')
    return n,fps


def _preparar_quadro(anterior,atual,resultado,coerencia):
    """Reprojeta o desenho anterior no quadro atual e rejeita desoclusões."""
    if anterior is None:
        return atual,None,'inicio'
    # A mudança de cor detecta alguns cortes de mesma luminância.
    a=cv.resize(anterior,(64,36),interpolation=cv.INTER_AREA)
    b=cv.resize(atual,(64,36),interpolation=cv.INTER_AREA)
    if cv.absdiff(a,b).mean()>54:
        return atual,None,'corte'
    if not coerencia:
        return atual,None,'independente'
    campos,motivo=acabamento_acao.campos(anterior,atual)
    if motivo in ('corte','oclusao'):
        return atual,None,motivo
    if motivo=='pausa':
        # Repetir a inferência sobre a fonte evita acumular estilos em uma pausa.
        return atual,None,motivo
    h,w=atual.shape[:2]
    _,volta,_,confianca=campos
    mapa=volta.copy()
    mapa[:,:,0]+=np.arange(w,dtype=np.float32)
    mapa[:,:,1]+=np.arange(h,dtype=np.float32)[:,None]
    def projetar(frame):
        return cv.remap(frame,mapa,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    ant=projetar(anterior)
    pintado=projetar(resultado)
    erro=cv.absdiff(ant,atual).max(axis=2).astype(np.float32)
    # Correspondência em ambos os sentidos e semelhança fotométrica local.
    confianca*=np.clip(1-erro/56.,0.,1.)
    peso=cv.GaussianBlur(confianca,(5,5),0)*(coerencia*.72)
    peso[erro>=56]=0.
    # Atualiza o conteúdo na trajetória e transporta apenas parte do estilo.
    referencia=cv.blendLinear(atual,pintado,1-peso,peso)
    return referencia,(pintado,peso*.29),motivo


def _bordas(img):
    cinza=cv.cvtColor(img,cv.COLOR_BGR2GRAY)
    return cv.Canny(cv.GaussianBlur(cinza,(3,3),.8),70,155,L2gradient=True)


def _alinhar(img):
    h,w=img.shape[:2]
    return cv.copyMakeBorder(img,0,(-h)%8,0,(-w)%8,cv.BORDER_REFLECT_101)


def _png(img):
    ok,buf=cv.imencode('.png',img,[cv.IMWRITE_PNG_COMPRESSION,3])
    _exigir(ok and len(buf)<=MAX_PNG,'Não foi possível codificar o quadro.')
    return buf.tobytes()


def _ler_png(dados,w,h):
    _exigir(0<len(dados)<=MAX_PNG,'Tamanho de quadro inválido.')
    with Image.open(io.BytesIO(dados),formats=('PNG',)) as imagem:
        _exigir(imagem.size==(w,h) and getattr(imagem,'n_frames',1)==1,
                'O ComfyUI precisa devolver uma imagem com a resolução solicitada.')
        return cv.cvtColor(np.asarray(imagem.convert('RGB')),cv.COLOR_RGB2BGR)


def _subir(http,imagem,nome):
    # Arquivos temporários privados da execução. Os nomes não vêm da mídia.
    obj=neural._json(http,'/upload/image','POST',data={'type':'temp','overwrite':'true'},
                     files={'image':(nome,_png(imagem),'image/png')},timeout=90)
    _exigir(obj.get('name')==nome and obj.get('type')=='temp' and not obj.get('subfolder'),
            'O ComfyUI não confirmou a entrada temporária.')
    return nome+' [temp]'


def _aguardar(http,grafo,controlar):
    controlar()
    resp=neural._json(http,'/prompt','POST',json={'prompt':grafo},timeout=60)
    job=resp.get('prompt_id')
    _exigir(isinstance(job,str) and re.fullmatch(r'[0-9a-fA-F-]{1,64}',job)
            and not resp.get('node_errors'),'O ComfyUI rejeitou o grafo de redesenho.')
    try:
        while True:
            controlar()
            hist=neural._json(http,'/history/'+job,limite=8*MIB).get(job)
            if hist:
                status=hist.get('status',{})
                _exigir(status.get('status_str')!='error','O ComfyUI falhou ao desenhar o quadro.')
                saida=hist.get('outputs',{}).get('8')
                if saida is not None:
                    return saida
                _exigir(not status.get('completed'),'Quadro ausente no histórico.')
            time.sleep(.4)
    except (TimeoutError,InterruptedError):
        try:
            http.post('/queue',json={'delete':[job]},timeout=5)
        except httpx.HTTPError:
            pass
        raise


def _desenhar(http,d,modelo,ref,original,semente,prefixo,controlar):
    controlar()
    imagem=_alinhar(ref)
    fonte=_subir(http,imagem,prefixo+'-a.png')
    aresta=None
    if d['contorno']:
        controlar()
        aresta=_subir(http,_alinhar(_bordas(original)),prefixo+'-b.png')
    saida=_aguardar(http,_grafo(d,modelo,fonte,aresta,semente),controlar)
    itens=saida.get('images',[])
    _exigir(isinstance(itens,list) and len(itens)==1,'Saída múltipla ou vazia.')
    obj=itens[0]
    _exigir(isinstance(obj,dict) and obj.get('type')=='temp' and not obj.get('subfolder')
            and isinstance(obj.get('filename'),str) and
            re.fullmatch(r'ComfyUI_temp_[A-Za-z0-9]{1,32}_\d{1,12}_?\.png',obj['filename']),
            'O ComfyUI devolveu um nome inesperado para o quadro.')
    receber={'filename':obj['filename'],'type':'temp','subfolder':''}
    dados=bytearray()
    controlar()
    with http.stream('GET','/view',params=receber,timeout=90) as resp:
        resp.raise_for_status()
        for parte in resp.iter_bytes(MIB):
            controlar()
            _exigir(len(dados)+len(parte)<=MAX_PNG,'Quadro de saída excessivo.')
            dados.extend(parte)
    h,w=ref.shape[:2]
    return _ler_png(dados,imagem.shape[1],imagem.shape[0])[:h,:w].copy()


def _hash_arquivo(path,controlar):
    h=hashlib.sha256()
    with path.open('rb') as fp:
        while True:
            controlar()
            b=fp.read(4*MIB)
            if not b:
                return h.hexdigest()
            h.update(b)


def _chave(d,modelo,origem):
    # Um prazo maior ou uma nova tentativa continuam o mesmo trabalho.
    parametros={k:v for k,v in d.items() if k not in ('horas','retomar','video')}
    dados=[VERSAO,modelo,CONTROLE if d['contorno'] else None,origem,parametros]
    return hashlib.sha256(json.dumps(dados,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _local(path,diretorio=False):
    st=path.lstat()
    _exigir((stat.S_ISDIR(st.st_mode) if diretorio else stat.S_ISREG(st.st_mode) and st.st_nlink==1)
            and path.resolve()==path and
            not (getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024)),
            'Estado de redesenho redirecionado ou inválido.')
    return st


@contextmanager
def _reserva(chave,controlar):
    """A fila MCP já serializa o motor. A trava protege também chamadas locais."""
    import tarefas
    pasta=f.pasta('redesenhos')
    _local(pasta,True)
    base=pasta/chave
    base.mkdir(mode=0o700,exist_ok=True)
    _local(base,True)
    trava=base/'escrita.lock'
    try:
        with trava.open('xb') as fp:
            fp.write(b'1')
    except FileExistsError:
        pass
    _local(trava)
    with trava.open('r+b',buffering=0) as fp:
        tarefas.reservar(fp,controlar)
        yield base


def _arquivo(base,i):
    return base/f'{i:08d}.frame'


def _guardar(base,i,anterior,img,metodo):
    """Cada registro autentica a sequência completa que o produziu."""
    nome=_arquivo(base,i)
    if nome.exists() or nome.is_symlink():
        _local(nome)
    bruto=_png(img)
    header=struct.pack('>IB',i,METODOS.index(metodo))
    digest=hashlib.sha256(anterior+header)
    digest.update(bruto)
    soma=digest.digest()
    _exigir(shutil.disk_usage(base).free>=len(bruto)+64*MIB,
            'Sem espaço para o próximo quadro. Libere espaço e solicite novamente.')
    tmp=base/'proximo.part'
    if tmp.exists() or tmp.is_symlink():
        _local(tmp)
        tmp.unlink()
    try:
        with tmp.open('xb') as fp:
            fp.write(soma)
            fp.write(header)
            fp.write(bruto)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp,nome)
        if os.name=='posix':
            fd=os.open(base,os.O_RDONLY|os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        tmp.unlink(missing_ok=True)
    return soma


def _recuperar(base,i,anterior,w,h):
    path=_arquivo(base,i)
    if not path.exists() and not path.is_symlink():
        return None
    tamanho=_local(path).st_size
    if not 37<tamanho<=MAX_PNG+37:
        return None
    with path.open('rb') as fp:
        soma,header,bruto=fp.read(32),fp.read(5),fp.read(MAX_PNG+1)
    if len(header)!=5 or not bruto:
        return None
    index,classe=struct.unpack('>IB',header)
    hsh=hashlib.sha256(anterior+header)
    hsh.update(bruto)
    if index!=i or classe>=len(METODOS) or soma!=hsh.digest():
        return None
    try:
        return _ler_png(bruto,w,h),METODOS[classe],soma
    except (OSError,ValueError,Image.DecompressionBombError):
        return None


def _remover_concluidos(base,n):
    """Só remove registros deste trabalho depois de confirmar a publicação."""
    for i in range(n):
        frame=_arquivo(base,i)
        _local(frame)
        frame.unlink()


def _quadros(path,w,h,n,controlar):
    cmd=midia.BASE+['-threads','2','-noautorotate','-max_pixels','8294400',
         *midia.entrada(path),'-map','0:V:0','-an','-vsync','0','-pix_fmt','bgr24',
         '-threads','1','-frames:v',str(n+1),'-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,creationflags=midia.FLAGS) as proc:
        try:
            for _ in range(n):
                controlar()
                bruto=proc.stdout.read(w*h*3)
                _exigir(len(bruto)==w*h*3,'Quadro de origem ausente ou inválido.')
                yield np.frombuffer(bruto,dtype=np.uint8).reshape(h,w,3)
            _exigir(not proc.stdout.read(1) and proc.wait(timeout=45)==0,
                    'A contagem de quadros não corresponde à decodificação.')
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def _pintar(base,chave,path,info,n,fps,d,modelo,progress,controlar,estilo=None):
    w,h=info['largura'],info['altura']
    cortes={round(s*fps) for s in d['cortes']}
    _exigir(all(i<n for i in cortes),'O corte informado excede o último quadro.')
    recuperar=d['retomar']
    anterior=pintado=None
    soma=bytes.fromhex(chave)
    retomados=0
    plano=0
    contagem=dict.fromkeys(METODOS,0)
    prefixo='crossing-'+f.uid()
    motor_conferido=False
    inicio=None
    quadros=_quadros(path,w,h,n,controlar)
    try:
        with (wan.cliente() if estilo is None else nullcontext()) as http:
            for i,atual in enumerate(quadros):
                controlar()
                cache=_recuperar(base,i,soma,w,h) if recuperar else None
                if cache is not None:
                    novo,metodo,soma=cache
                    retomados+=1
                else:
                    # A partir da primeira quebra a continuação inteira precisa
                    # ser recalculada, mesmo que ainda existam PNGs posteriores.
                    recuperar=False
                    if not motor_conferido:
                        if estilo is None:
                            rel=_recursos(http,modelo,d['contorno'])
                            _exigir(rel['disponivel'],'Faltam no ComfyUI: '+', '.join(rel['ausentes']))
                        else:
                            motor_cpu=_sessao_estilo(estilo)
                        motor_conferido=True
                        inicio=time.monotonic()
                    if i and i in cortes:
                        ref,ajuste,metodo=atual,None,'manual'
                    else:
                        ref,ajuste,metodo=_preparar_quadro(anterior,atual,pintado,d['coerencia'])
                    if metodo in ('manual','corte'):
                        plano=i
                    seed=(d['semente']+plano)%(2**63)
                    progress(.02+.88*i/n,f'Redesenhando quadro {i+1} de {n}. {retomados} retomados.')
                    if estilo is None:
                        novo=_desenhar(http,d,modelo,ref,atual,seed,prefixo,controlar)
                    else:
                        novo=_estilizar(motor_cpu,ref,atual,d['forca'],controlar)
                    if ajuste is not None:
                        reprojecao,peso=ajuste
                        novo=cv.blendLinear(novo,reprojecao,1-peso,peso)
                    soma=_guardar(base,i,soma,novo,metodo)
                if metodo in ('manual','corte'):
                    plano=i
                contagem[metodo]+=1
                anterior,pintado=atual,novo
                if cache is not None:
                    progress(.02+.88*(i+1)/n,f'Conferindo quadro salvo {i+1} de {n}.')
                elif i+1<n:
                    estimativa=(time.monotonic()-inicio)*(n-i-1)/(i+1-retomados)
                    progress(.02+.88*(i+1)/n,
                             f'Quadro {i+1} de {n} salvo. Estimativa restante de {estimativa/60:.1f} min.')
    finally:
        quadros.close()
    return retomados,contagem


def _montar(arquivo,base,chave,path,info,n,fps,progress,controlar):
    w,h=info['largura'],info['altura']
    limite=min(65536*MIB,shutil.disk_usage(arquivo.parent).free-64*MIB)
    _exigir(limite>16*MIB,'Libere espaço para montar o novo vídeo.')
    cmd=midia.BASE+['-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}',
        '-r',f'{fps.numerator}/{fps.denominator}','-i','pipe:0',*midia.entrada(path),
        '-map','0:v:0','-map','1:a:0?','-map_metadata','-1','-map_chapters','-1',
        '-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p','-threads','3',
        '-c:a','copy','-t',f'{float(n/fps):.9f}','-fs',str(limite),'-movflags','+faststart',str(arquivo)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,creationflags=midia.FLAGS) as proc:
        soma=bytes.fromhex(chave)
        try:
            for i in range(n):
                controlar()
                salvo=_recuperar(base,i,soma,w,h)
                _exigir(salvo is not None,'Um quadro salvo mudou. Retome o trabalho para reconstruí-lo.')
                frame,_,soma=salvo
                proc.stdin.write(np.ascontiguousarray(frame).data)
                if i%20==0:
                    progress(.9+.07*(i+1)/n,f'Montando o MP4. Quadro {i+1} de {n}.')
            proc.stdin.close()
            prazo=time.monotonic()+600
            while proc.poll() is None:
                controlar()
                if time.monotonic()>=prazo:
                    raise TimeoutError('Tempo excedido ao finalizar o MP4.')
                time.sleep(.1)
            _exigir(proc.returncode==0 and 0<arquivo.stat().st_size<limite,'Falha ao codificar o MP4.')
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
    final=midia.sondar(arquivo)
    _exigir(_relogio(arquivo,final,controlar)==(n,fps)
            and (final['largura'],final['altura'])==(w,h) and final['audio']==info['audio']
            and abs(final['duracao']-float(n/fps))<=.08,
            'O vídeo de saída divergiu da resolução, duração, cadência ou áudio originais.')
    return final


def executar(op:dict,progress,cancel)->dict:
    """Os parâmetros visuais e bytes de origem formam a chave da retomada."""
    d=_config(op)
    inicio=time.monotonic()
    limite=inicio+d['horas']*3600
    def controlar():
        if cancel():
            raise InterruptedError('Redesenho cancelado. Quadros validados preservados.')
        if time.monotonic()>=limite:
            raise TimeoutError('Prazo de redesenho atingido. Repita com retomar ativo para continuar.')
        return False

    controlar()
    progress(.005,'Conferindo o relógio e o conteúdo do vídeo original.')
    path,info=_fonte(d)
    n,fps=_relogio(path,info,controlar)
    origem=_hash_arquivo(path,controlar)
    estilo=None
    if d['motor']=='estilo_onnx':
        modelo,estilo=_estilo_local()
        chave=_chave(d,[modelo,hashlib.sha256(estilo).hexdigest()],origem)
    else:
        modelo=_modelo()
        chave=_chave(d,modelo,origem)
    try:
        with _reserva(chave,controlar) as base:
            retomados,metodos=_pintar(base,chave,path,info,n,fps,d,modelo,progress,controlar,estilo)
            controlar()
            progress(.9,'Montando os quadros e copiando a primeira faixa de áudio.')
            with tempfile.TemporaryDirectory(prefix='crossing-redesenho-') as tmp:
                saida=Path(tmp)/'redesenho.mp4'
                meta=_montar(saida,base,chave,path,info,n,fps,progress,controlar)
                progress(.98,'Conferindo a integridade da origem e da nova versão.')
                _exigir(_hash_arquivo(f.recurso(d['video'],('.mp4',)),controlar)==origem,
                        'O MP4 de origem foi alterado durante o redesenho.')
                controlar()
                destino=f.pasta('exportados')/('redesenho-'+f.uid()+'.mp4')
                fonte=midia.publicar(saida,destino)
            avisos=[]
            if estilo is not None:
                avisos.append('Estilo fixo na CPU. Texto, negativo, semente, passos, CFG e ControlNet não são usados.')
            try:
                _remover_concluidos(base,n)
            except (OSError,ValueError):
                avisos.append('MP4 pronto. Alguns quadros de retomada permaneceram na biblioteca.')
            return dict(fonte=fonte,original=d['video'],modelo=modelo,motor=d['motor'],
                        controlnet=CONTROLE if d['contorno'] else None,quadros=n,
                        fps=float(fps),retomados=retomados,redesenhados=n-retomados,
                        metodos=metodos,semente=d['semente'] if estilo is None else None,avisos=avisos,
                        tempo_segundos=round(time.monotonic()-inicio,3),**meta)
    except (httpx.HTTPError,KeyError,TypeError,AttributeError,RecursionError,
            json.JSONDecodeError) as exc:
        raise ValueError('ComfyUI ausente ou resposta inválida. Verifique a conexão e retome o trabalho.') from exc
