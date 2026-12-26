"""Pré-visualização articulada por OpenPose COCO18. Nenhuma distância é medida."""
from __future__ import annotations

from contextlib import ExitStack
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import zipfile

import cv2 as cv
import imageio_ffmpeg
import numpy as np

import filme


PASSES = ('cor', 'mascaras', 'profundidade', 'contorno')
CAMERAS = ('frontal', 'orbita', 'alta', 'aproximar')
MOTORES = ('automatico', 'cpu', 'blender')
TAMANHOS = {'rascunho':640, 'hd':1280, 'fullhd':1920, 'original':0}
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
MIB = 1024**2
DISTANCIA = 6.
FOCAL = 1.64  # Em alturas de quadro. Convenção de câmera do arquivo Blender.
PISO = -1.37
AVISO = ('A profundidade e a orientação dos membros são estimativas a partir das poses 2D. '
         'Os volumes não reproduzem uma medição de distância nem os detalhes da roupa.')


def _blender():
    config = os.environ.get('CROSSING_BLENDER') or os.environ.get('TRAVESSIA_BLENDER')
    if not config:
        return None
    caminho = Path(config)
    if (not caminho.is_absolute() or caminho.name.lower() not in ('blender','blender.exe')
            or not caminho.is_file() or not os.access(caminho,os.X_OK)):
        return None
    return caminho.resolve()


def diagnostico():
    return dict(cpu=True, blender=bool(_blender()), passes=list(PASSES), cameras=list(CAMERAS),
                formato='OpenPose COCO18 normalizado v1', profundidade_estimada=True,
                limite_quadros=3600, limite_segundos=120, aviso=AVISO)


def _parar(cancel):
    if cancel():
        raise InterruptedError('Prévia de poses cancelada.')


def _numero(valor):
    return type(valor) in (int,float) and -1.e12 < valor < 1.e12


def _carregar(nome):
    if not isinstance(nome,str) or not nome.replace(chr(92),'/').startswith(('gerados/','midia/')):
        raise ValueError('Escolha um JSON de poses de midia/ ou gerados/.')
    arq = filme.recurso(nome,('.json',))
    if arq.stat().st_size>16*MIB:
        raise ValueError('O arquivo de poses ultrapassa 16 MiB.')
    with arq.open('rb') as origem:
        raw = origem.read(16*MIB+1)
    if len(raw)>16*MIB or raw.count(b'[')>141000:
        raise ValueError('Conjunto de poses excede o limite.')
    try:
        doc = json.loads(raw.decode('utf-8-sig'))
    except (ValueError,RecursionError) as exc:
        raise ValueError('JSON de poses inválido.') from exc
    if not isinstance(doc,dict) or type(doc.get('versao')) is not int or doc['versao']!=1:
        raise ValueError('Use o esquema de poses versão 1.')
    w,h,fps,quadros = (doc.get(x) for x in ('largura','altura','fps','quadros'))
    if (not all(type(n) is int and 16<=n<=8192 for n in (w,h)) or not .2<=w/h<=5
            or not _numero(fps) or not 1<=fps<=120):
        raise ValueError('Dimensões ou frequência de quadros inválidas.')
    if not isinstance(quadros,list) or not 1<=len(quadros)<=3600 or len(quadros)/fps>120:
        raise ValueError('Use de 1 a 3600 quadros e duração de até 120 segundos.')
    for n,quadro in enumerate(quadros):
        if not isinstance(quadro,list) or not 1<=len(quadro)<=2:
            raise ValueError(f'Quadro {n} precisa de um ou dois atores.')
        for ator in quadro:
            if not isinstance(ator,list) or len(ator)!=18:
                raise ValueError(f'Quadro {n} requer 18 pontos COCO18 por ator.')
            for p in ator:
                if (not isinstance(p,list) or len(p)!=3 or
                        not all(_numero(x) and 0<=x<=1 for x in p) or
                        (p[2]==0 and (p[0]!=0 or p[1]!=0))):
                    raise ValueError(f'Quadro {n} requer [x, y, confiança] entre 0 e 1 ou [0, 0, 0].')
    return w,h,float(fps),quadros


def _opcoes(op):
    if not isinstance(op,dict):
        raise ValueError('Informe as opções de bloqueio.')
    motor = op.get('motor','automatico')
    cam = op.get('camera','frontal')
    res = op.get('resolucao','hd')
    frente = op.get('frente',1)
    png = op.get('png',False)
    if (motor not in MOTORES or cam not in CAMERAS or type(res) is not str or res not in TAMANHOS
            or type(frente) is not int or frente not in (1,2) or type(png) is not bool):
        raise ValueError('Motor, câmera, resolução, ator em primeiro plano ou opção PNG inválidos.')
    exe = None if motor=='cpu' else _blender()
    if motor=='blender' and not exe:
        raise ValueError('Blender ausente. Configure CROSSING_BLENDER no ambiente do operador.')
    w,h,fps,quadros = _carregar(op.get('poses'))
    inicio = op.get('inicio_quadro',0)
    fim = op.get('fim_quadro')
    if fim is None:
        fim = len(quadros)
    if not (type(inicio) is int and type(fim) is int and 0<=inicio<fim<=len(quadros)):
        raise ValueError('Intervalo de quadros inválido. O quadro final é exclusivo.')
    if res=='original' and (max(w,h)>2048 or w*h>2_211_840):
        raise ValueError('Resolução original acima de 2,21 MP ou de 2048 pixels por lado. Use fullhd.')
    s = TAMANHOS[res]/max(w,h) if res!='original' else 1.
    largura,altura = (2*max(8,round(x*s/2)) for x in (w,h))
    if res=='fullhd' and largura*altura>1920*1080:
        s = math.sqrt(1920*1080/(largura*altura))
        largura,altura = 2*round(largura*s/2),2*round(altura*s/2)
    if res=='hd' and largura*altura>1280*720:
        s = math.sqrt(1280*720/(largura*altura))
        largura,altura = 2*round(largura*s/2),2*round(altura*s/2)
    if type(op.get('cinema',False)) is not bool:raise ValueError('Use um booleano em cinema.')
    if op.get('cinema'):
        if not exe:raise ValueError('cinema requer Blender configurado e motor blender ou automatico.')
        if fim-inicio>120 or (fim-inicio)*largura*altura>56_000_000:
            raise ValueError('Divida o plano do Cycles em até 120 quadros e 56 megapixels totais por tarefa.')
    dados = quadros[inicio:fim]
    if not any(any(p[2] for p in ator[:14]) for q in dados for ator in q):
        raise ValueError('O intervalo selecionado não contém articulações visíveis.')
    return dados,dict(largura=largura,altura=altura,fps=fps,quadros=fim-inicio,
                      inicio_quadro=inicio,fim_quadro=fim,camera=cam,frente=frente,
                      duracao=(fim-inicio)/fps),exe,png


def _camera(nome,u):
    # Em coordenadas de cena, X aponta à direita, Y para o fundo, Z para cima.
    yaw = math.radians(34*(u-.5)) if nome=='orbita' else 0.
    pitch = math.radians(22 if nome=='alta' else 5 if nome=='orbita' else 0)
    distancia = DISTANCIA*(1-.155*(u*u*(3-2*u))) if nome=='aproximar' else DISTANCIA
    cx,sx,cz,sz = math.cos(yaw),math.sin(yaw),math.cos(pitch),math.sin(pitch)
    frente = (-sx*cz,cx*cz,-sz)
    return dict(posicao=[-x*distancia for x in frente],direita=(cx,sx,0.),
                frente=frente,cima=(-sx*sz,cx*sz,cz))


def _medidas(quadros,aspecto):
    """Estima a escala sem depender da postura vertical durante saltos."""
    estimadas = np.zeros((len(quadros),2),np.float64)
    for i,q in enumerate(quadros):
        for a,ator in enumerate(q):
            amostras = []
            for j,k,frac in ((1,8,.303),(1,11,.303),(2,3,.176),(3,4,.16),
                             (5,6,.176),(6,7,.16),(8,9,.24),(9,10,.24),(11,12,.24),
                             (12,13,.24),(0,1,.119),(2,5,.232)):
                p,b = ator[j],ator[k]
                if p[2] and b[2]:
                    d = math.hypot((p[0]-b[0])*aspecto,p[1]-b[1])
                    if d>.008:
                        amostras.append(d/frac)
            if amostras:
                estimadas[i,a] = float(np.median(amostras))
    for j in range(2):
        am = estimadas[:,j]
        indices = np.flatnonzero(am)
        if len(indices):
            am[:] = np.interp(np.arange(len(am)),indices,am[indices])
            am[:] = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(am,(2,2),mode='edge'),5),axis=1)
        else:
            am[:] = .52
    return np.clip(estimadas,.09,1.38)


def _pontos(ator,escala,aspecto,indice,frente):
    """Retroprojeção nos raios da câmera frontal, com ordem de oclusão explícita."""
    plano = -.255 if indice==frente else .255
    tamanho = escala*(DISTANCIA+plano)/FOCAL
    lado = -1 if indice==1 else 1
    desvios = {0:-.045,1:0,2:.071*lado,5:-.071*lado,8:.041*lado,11:-.041*lado}
    for i,j,frac,sinal in ((2,3,.176,lado),(3,4,.16,lado),(5,6,.176,-lado),(6,7,.16,-lado),
                           (8,9,.24,lado),(9,10,.24,lado),(11,12,.24,-lado),(12,13,.24,-lado)):
        x,y,c = ator[i]
        u,v,b = ator[j]
        encurtado = 0.
        if c*b:
            comprimento = math.hypot(aspecto*(x-u),y-v)/escala
            encurtado = math.sqrt(max(0.,frac**2-comprimento**2))
        desvios[j] = .78*desvios[i]+sinal*(.014+.29*encurtado)
    pontos = {}
    for i,(x,y,c) in enumerate(ator):
        if not c:
            continue
        d = plano+max(-.212,min(.212,tamanho*desvios.get(i,-.031)))
        f = (DISTANCIA+d)/FOCAL
        pontos[i] = np.array([(x-.5)*aspecto*f,d,(.5-y)*f])
    return pontos,tamanho


def _corpo(ator,escala,aspecto,indice,frente):
    p,s = _pontos(ator,escala,aspecto,indice,frente)
    cor = (34,172,211) if indice==1 else (245,108,61)
    claro = (132,229,242) if indice==1 else (255,186,111)
    escuro = (25,64,94) if indice==1 else (113,49,50)
    pecas = []
    def parte(nome,a,b,raio,material,extra=.52):
        if a is None or b is None:
            return
        eixo = b-a
        comp = float(np.linalg.norm(eixo))
        centro = (a+b)*.5
        r = raio*s
        vetor = (eixo/comp).tolist() if comp>1.e-7 else [0.,0.,1.]
        pecas.append([nome,indice,material,centro.tolist(),vetor,r,max(r,comp*.5+extra*r)])
    def esfera(nome,a,raio,material):
        parte(nome,a,a,raio,material)
    def medio(i,j):
        if i in p and j in p:
            return (p[i]+p[j])*.5
        return p.get(i,p.get(j))

    base = medio(8,11)
    topo = p.get(1,medio(2,5))
    if topo is not None and base is not None:
        meio = .52*topo+.48*base
        parte('Centro',meio,base,.069,escuro)
        parte('Torax',topo,meio,.093,cor)
    parte('Ombros',p.get(2),p.get(5),.062,cor)
    parte('Pelve',p.get(8),p.get(11),.067,cor)
    cabeca = p.get(0,medio(14,15))
    if cabeca is None:
        cabeca = medio(16,17)
    if cabeca is not None:
        parte('Pescoco',topo,cabeca,.036,escuro)
        eixo = cabeca-topo if topo is not None else np.array([0.,0.,1.])
        eixo = eixo/max(1.e-6,np.linalg.norm(eixo))
        parte('Cabeca',cabeca-.03*s*eixo,cabeca+.046*s*eixo,.059,claro)
        if 0 in p:
            nariz = cabeca+np.array([0,-.053*s,0])
            esfera('Rosto',nariz,.014,escuro)
    for lado,i,j in (('D',2,8),('E',5,11)):
        for k,nome,r,material in ((i,'Braco',.034,cor),(i+1,'Antebraco',.032,claro),
                                  (j,'Coxa',.047,cor),(j+1,'Perna',.037,claro)):
            parte(nome+lado,p.get(k),p.get(k+1),r,material,.27)
        for k,nome,r,material in ((i,'Ombro',.045,claro),(i+1,'Cotovelo',.031,escuro),
                                  (i+2,'Mao',.037,cor),(j,'Quadril',.045,escuro),
                                  (j+1,'Joelho',.037,escuro),(j+2,'Tornozelo',.029,escuro)):
            esfera(nome+lado,p.get(k),r,material)
        if j+2 in p:
            tornozelo = p[j+2]
            sentido = 1 if indice==1 else -1
            parte('Pe'+lado,tornozelo,tornozelo+s*np.array([sentido*.065,-.012,-.014]),.026,cor)
    return pecas


class _Visor:
    """Interseção analítica de raios com os elipsoides de cada articulação."""
    def __init__(self,w,h):
        self.w,self.h = w,h
        self.f = h*FOCAL
        self.x = (np.arange(w,dtype=np.float32)+.5-w*.5)/self.f
        self.z = (h*.5-np.arange(h,dtype=np.float32)-.5)/self.f
        x,y = np.meshgrid(self.x,self.z)
        brilho = np.exp(-x*x*3-y*y*10)
        self.fundo = (np.float32([11,15,27])+brilho[...,None]*np.float32([23,36,47])).astype(np.uint8)

    def _volume(self,peca):
        nome,ator,cor,centro,eixo,r,l = peca
        cx,cy,cz = self.rot@(np.asarray(centro)-self.pos)
        nx,ny,nz = self.rot@eixo
        # A caixa englobante é projetada antes de lançar os raios.
        extra = math.sqrt(max(0.,l*l-r*r))
        dx,dy,dz = (math.hypot(r,n*extra) for n in (nx,ny,nz))
        if cy<=dy:
            return
        def recorte(c,d,lim):
            sup = c+d
            inf = c-d
            a = inf/(cy-dy if inf<0 else cy+dy)
            b = sup/(cy+dy if sup<0 else cy-dy)
            return max(0,math.floor(lim*.5+a*self.f)),min(lim,math.ceil(lim*.5+b*self.f))
        a,b = recorte(cx,dx,self.w)
        i,j = recorte(-cz,dz,self.h)
        if a>=b or i>=j:
            return
        x,z = self.x[None,a:b],self.z[i:j,None]
        g = r*r/(l*l)-1
        q = cx*nx+cy*ny+cz*nz
        dot = x*nx+ny+z*nz
        aa = x*x+1+z*z+g*dot*dot
        bb = x*cx+cy+z*cz+g*dot*q
        cc = cx*cx+cy*cy+cz*cz+g*q*q-r*r
        disc = bb*bb-aa*cc
        profundidade = (bb-np.sqrt(np.maximum(0,disc)))/aa
        atual = self.zbuf[i:j,a:b]
        vis = (disc>0)&(profundidade<atual)&(profundidade>0)
        if not vis.any():
            return
        atual[vis] = profundidade[vis]
        self.id[i:j,a:b][vis] = 127 if ator==1 else 255
        # Normal da superfície. As cores e os mapas compartilham o teste Z.
        u,v = np.nonzero(vis)
        d = profundidade[u,v]
        eixo = g*(dot[u,v]*d-q)
        px,py,pz = d*x[0,v]-cx+nx*eixo,d-cy+ny*eixo,d*z[u,0]-cz+nz*eixo
        norma = 1/np.sqrt(np.maximum(1.e-10,px*px+py*py+pz*pz))
        dif = np.maximum(0,(-.48*px-.61*py+.63*pz)*norma)
        gloss = np.clip((-.26*px-.902*py+.34*pz)*norma,0,1)**19
        borda = np.clip(1+py*norma,0,1)**3
        rgb = ((.38+.67*dif[:,None])*np.float32(cor)+
               (gloss*.47+borda*.53)[:,None]*np.float32([194,226,255]))
        self.rgb[u+i,v+a] = np.minimum(255,rgb).astype(np.uint8)

    def quadro(self,pecas,cam):
        self.rot = np.asarray([cam['direita'],cam['frente'],cam['cima']])
        self.pos = np.asarray(cam['posicao'])
        self.zbuf = np.full((self.h,self.w),100.,np.float32)
        self.id = np.zeros((self.h,self.w),np.uint8)
        self.rgb = self.fundo.copy()
        def projetar(x,y):
            a,d,b = self.rot@(np.array([x,y,PISO])-self.pos)
            return round(self.w*.5+self.f*a/d),round(self.h*.5-self.f*b/d)
        for m in range(-8,9):
            cor = (48,72,90) if m==0 else (33,49,68)
            cv.line(self.rgb,projetar(m,-3),projetar(m,10),cor,1,cv.LINE_AA)
            if m>=-3:
                cv.line(self.rgb,projetar(-10,m),projetar(10,m),cor,1,cv.LINE_AA)
        for peca in pecas:
            self._volume(peca)
        prof = np.where(self.id,np.clip((DISTANCIA+1.8-self.zbuf)*70.,8,255),0).astype(np.uint8)
        k = np.ones((3,3),np.uint8)
        bordas = (cv.morphologyEx(self.id,cv.MORPH_GRADIENT,k)>0)
        bordas |= cv.morphologyEx(prof,cv.MORPH_GRADIENT,k)>8
        return dict(cor=self.rgb,mascaras=self.id,profundidade=prof,contorno=255*bordas.astype(np.uint8))


def _fechar(proc):
    if proc.poll() is None:
        proc.kill()
    if proc.stdin:
        try:
            proc.stdin.close()
        except OSError:
            pass
    proc.wait()


def _encoder(nome,destino,w,h,fps,stack):
    cor = nome in ('cor','comparacao')
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-v','error','-xerror',
           '-f','rawvideo','-s',f'{w}x{h}','-pix_fmt','rgb24' if cor else 'gray',
           '-framerate',str(Fraction(str(fps)).limit_denominator(100000)),'-i','pipe:0',
           '-an','-c:v','libx264','-threads','2','-preset','veryfast','-crf','15' if cor else '0',
           '-pix_fmt','yuv420p','-movflags','+faststart',str(destino)]
    proc = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,creationflags=FLAGS)
    stack.callback(_fechar,proc)
    return proc


def _aguardar(proc,cancel,segundos):
    fim = time.monotonic()+segundos
    while proc.poll() is None:
        _parar(cancel)
        if time.monotonic()>fim:
            raise TimeoutError('O motor de bloqueio excedeu o tempo disponível.')
        time.sleep(.08)
    return proc.returncode


def _exportar_blender(exe,raiz,cancel):
    script = Path(__file__).resolve().with_name('blender_cena.py')
    comando = [str(exe),'--background','--factory-startup','--disable-autoexec',
               '--python-exit-code','7','--python',str(script),'--',str(raiz)]
    env = os.environ.copy()
    for var in list(env):
        if var.startswith(('BLENDER_USER_','PYTHON')):
            env.pop(var)
    env.update(BLENDER_USER_CONFIG=str(raiz/'config'),BLENDER_USER_SCRIPTS=str(raiz/'scripts'),
               TMPDIR=str(raiz),TEMP=str(raiz),TMP=str(raiz),PYTHONDONTWRITEBYTECODE='1')
    log = raiz/'blender.log'
    with log.open('wb') as fp, ExitStack() as stack:
        proc = subprocess.Popen(comando,stdin=subprocess.DEVNULL,stdout=fp,stderr=fp,
                                cwd=raiz,creationflags=FLAGS,env=env)
        stack.callback(_fechar,proc)
        codigo = _aguardar(proc,cancel,1200)
    cena = raiz/'cena.blend'
    if codigo or not cena.is_file() or cena.stat().st_size<1024:
        with log.open('rb') as fp:
            fp.seek(max(0,log.stat().st_size-4096))
            linhas = fp.read().decode('utf8','replace').splitlines()
        erro = next((s for s in reversed(linhas) if 'Error:' in s),'')
        raise ValueError(f'Blender não gerou a cena (código {codigo}). {erro[:220]}'.strip())
    return cena


def _publicar(arquivos,cancel):
    pasta = filme.pasta('gerados')
    if shutil.disk_usage(pasta).free < sum(f.stat().st_size for f in arquivos.values())+32*MIB:
        raise OSError('Espaço insuficiente para publicar os passes.')
    prefixo = 'bloqueio-'+filme.uid()
    criados = {}
    try:
        for nome,src in arquivos.items():
            _parar(cancel)
            dst = pasta/(prefixo+('-'+nome if nome in (*PASSES,'comparacao','cinema') else '')+src.suffix)
            with src.open('rb') as origem,dst.open('xb') as saida:
                criados[nome] = dst
                while bloco:=origem.read(MIB):
                    _parar(cancel)
                    saida.write(bloco)
        _parar(cancel)
        return {k:v.relative_to(filme.HOME).as_posix() for k,v in criados.items()}
    except BaseException:
        for p in criados.values():
            p.unlink(missing_ok=True)
        raise


class _Comparacao:
    """Prova simultânea com rótulos fora dos passes usados para condicionamento."""
    def __init__(self,w,h):
        from PIL import Image,ImageDraw,ImageFont
        self.w,self.h=w//2,h//2
        self.rotulos=[]
        tamanho=min(24,min(self.w,self.h)//18)
        if tamanho<9:return
        fonte=ImageFont.truetype(str(filme.BASE/'fontes'/'Inter-Regular.ttf'),tamanho)
        for i,legenda in enumerate(('Volume','Máscara  /  Mask','Profundidade  /  Depth','Contorno  /  Edges')):
            a=int(fonte.getlength(legenda))+tamanho*3
            if a>self.w-2*tamanho:continue
            faixa=Image.new('RGB',(a,tamanho*2),'#101925')
            desenho=ImageDraw.Draw(faixa)
            desenho.rectangle((0,0,3,tamanho*2),fill='#58dec9')
            desenho.text((tamanho,tamanho),legenda,font=fonte,anchor='lm',fill='#f2f6fe')
            self.rotulos.append((i,np.asarray(faixa),tamanho))

    def quadro(self,mapas):
        w,h=self.w,self.h
        tela=np.empty((2*h,2*w,3),np.uint8)
        for i,nome in enumerate(PASSES):
            a=cv.resize(mapas[nome],(w,h),interpolation=cv.INTER_AREA)
            x,y=(i%2)*w,(i//2)*h
            tela[y:y+h,x:x+w]=a if a.ndim==3 else a[:,:,None]
        for i,faixa,m in self.rotulos:
            x,y=(i%2)*w+m,(i//2)*h+m
            tela[y:y+faixa.shape[0],x:x+faixa.shape[1]]=faixa
        tela[h-1:h+1,:]=tela[:,w-1:w+1]=(42,54,72)
        return tela


def executar(op,progress,cancel):
    """Exporta em ordem temporal sem modificar a fonte nem o projeto."""
    _parar(cancel)
    progress(.01,'Validando poses COCO18')
    dados,meta,exe,png = _opcoes(op)
    w,h,n = meta['largura'],meta['altura'],meta['quadros']
    aspecto = w/h
    escalas = _medidas(dados,aspecto)
    avisos = [AVISO]
    if any(not p[2] for q in dados for ator in q for p in ator[:14]):
        avisos.append('Há articulações ausentes. Os membros sem pontos suficientes ficam ocultos.')
    if not exe and op.get('motor','automatico')=='automatico':
        avisos.append('Blender não configurado. Os quatro passes foram gerados em CPU.')
    with tempfile.TemporaryDirectory(prefix='crossing-bloqueio-') as tmp:
        raiz = Path(tmp).resolve()
        arquivos = {nome:raiz/(nome+'.mp4') for nome in PASSES}
        visor = _Visor(w,h)
        with ExitStack() as stack:
            if png:
                arquivos['png'] = raiz/'passes.zip'
                pacote = stack.enter_context(zipfile.ZipFile(arquivos['png'],'x',allowZip64=True))
                pacote.writestr('manifesto.json',json.dumps(dict(**meta,passes=PASSES,
                    mascaras={'fundo':0,'ator1':127,'ator2':255},aviso=AVISO),ensure_ascii=False))
            if exe:
                cena = stack.enter_context((raiz/'cena.jsonl').open('x',encoding='utf8'))
                cena.write(json.dumps(dict(**meta,focal=FOCAL,piso=PISO,cinema=op.get('cinema',False)))+'\n')
            procs = {k:_encoder(k,v,w,h,meta['fps'],stack) for k,v in arquivos.items() if k in PASSES}
            if op.get('comparar'):
                grade=_Comparacao(w,h)
                arquivos['comparacao']=raiz/'comparacao.mp4'
                procs['comparacao']=_encoder('comparacao',arquivos['comparacao'],w,h,meta['fps'],stack)
            for i,q in enumerate(dados):
                _parar(cancel)
                if i%24==0 and shutil.disk_usage(raiz).free<96*MIB:
                    raise OSError('Espaço insuficiente para os arquivos temporários.')
                u = i/max(1,n-1)
                cams = {nome:_camera(nome,u) for nome in CAMERAS}
                pecas = []
                for j,ator in enumerate(q):
                    pecas.extend(_corpo(ator,escalas[i,j],aspecto,j+1,meta['frente']))
                if exe:
                    cena.write(json.dumps([cams,pecas],separators=(',',':'),allow_nan=False)+'\n')
                mapas = visor.quadro(pecas,cams[meta['camera']])
                if op.get('comparar'):
                    procs['comparacao'].stdin.write(memoryview(grade.quadro(mapas)).cast('B'))
                for nome,img in mapas.items():
                    procs[nome].stdin.write(memoryview(img).cast('B'))
                    if png:
                        rgb = cv.cvtColor(img,cv.COLOR_RGB2BGR) if nome=='cor' else img
                        ok,buf = cv.imencode('.png',rgb,[cv.IMWRITE_PNG_COMPRESSION,2])
                        if not ok:
                            raise ValueError('Falha ao preparar sequência PNG.')
                        pacote.writestr(f'{nome}/{i:06d}.png',buf.tobytes())
                progress(.04+(.71 if exe else .9)*(i+1)/n,f'Guias de pose {i+1}/{n}')
            for proc in procs.values():
                proc.stdin.close()
            for nome,proc in procs.items():
                if _aguardar(proc,cancel,90) or arquivos[nome].stat().st_size<128:
                    raise ValueError(f'FFmpeg falhou no passe {nome}.')
        if exe:
            progress(.78,'Criando câmeras e volumes animados no Blender')
            try:
                if op.get('cinema') and shutil.disk_usage(raiz).free<6*w*h*n+128*MIB:
                    raise OSError('Espaço insuficiente para os quadros Cycles.')
                arquivos['blend'] = _exportar_blender(exe,raiz,cancel)
                if op.get('cinema'):
                    progress(.90,'Codificando a iluminação do Cycles')
                    alvo=raiz/'cinema.mp4'
                    with ExitStack() as pilha:
                        proc=_encoder('cor',alvo,w,h,meta['fps'],pilha)
                        for frame in range(1,n+1):
                            _parar(cancel)
                            caminho=raiz/f'plano-{frame:05d}.png'
                            im=cv.imdecode(np.fromfile(caminho,np.uint8),cv.IMREAD_COLOR)
                            if im is None or im.shape[:2]!=(h,w):raise ValueError('Quadro Cycles inválido.')
                            proc.stdin.write(cv.cvtColor(im,cv.COLOR_BGR2RGB).tobytes())
                        proc.stdin.close()
                        if _aguardar(proc,cancel,90) or alvo.stat().st_size<128:raise ValueError('Falha ao codificar o plano Cycles.')
                    arquivos['cinema']=alvo
            except InterruptedError:
                raise
            except (ValueError,OSError) as exc:
                if op.get('motor')=='blender' or op.get('cinema'):
                    raise
                avisos.append('Blender indisponível. Mantidos os passes em CPU. '+str(exc)[:250])
        progress(.97,'Salvando os passes sincronizados')
        produtos = _publicar(arquivos,cancel)
    progress(1.,'Bloqueio concluído')
    return dict(**meta,**{k:produtos.get(k) for k in (*PASSES,'png','blend','comparacao','cinema')},
                fonte=produtos.get('cinema',produtos['cor']),motor='blender' if 'blend' in produtos else 'cpu',
                render_passes='cpu',profundidade_estimada=True,avisos=avisos)
