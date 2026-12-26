"""Controle técnico por ator e amostragem do MP4. Os alertas pedem revisão humana."""
from __future__ import annotations

from bisect import bisect_right
from hashlib import blake2s
import math
from pathlib import Path
import re
import subprocess
import time

import cv2 as cv
import imageio_ffmpeg
import numpy as np


_W, _H = 192, 108
_JANELAS, _LOTE, _SEGUNDOS = 8, 12, 15


def _janela(fonte, inicio, prazo):
    """O demuxer recebe apenas o descritor já aberto. Nenhum protocolo de URL."""
    restante = prazo-time.monotonic()
    if restante <= 0:
        raise TimeoutError
    fonte.seek(0)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-nostats',
           '-loglevel', 'info' if inicio==0 else 'error', '-xerror',
           '-max_alloc', '268435456', '-max_pixels', str(8192*4320),
           '-threads', '2', '-ss', f'{inicio:.9f}', '-protocol_whitelist', 'fd',
           '-f', 'mov', '-enable_drefs', '0', '-use_absolute_path', '0', '-i', 'fd:',
           '-map', '0:V:0', '-an', '-sn', '-dn', '-frames:v', str(_LOTE),
           '-vf', f'scale={_W}:{_H}:flags=area,format=rgb24', '-threads', '1',
           '-fps_mode', 'passthrough', '-enc_time_base', 'demux',
           '-stats_mux_pre', 'pipe:2', '-stats_mux_pre_fmt', 'PTS={t}',
           '-f', 'rawvideo', 'pipe:1']
    p = subprocess.run(cmd, stdin=fonte, capture_output=True, timeout=restante,
                       creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode or len(p.stdout)%(_H*_W*3):
        raise ValueError(f'Falha ao decodificar o MP4 perto de {inicio:.3f} s. Confira o arquivo e o FFmpeg.')
    imagens = np.frombuffer(p.stdout,np.uint8).reshape(-1,_H,_W,3)
    pts = [inicio+float(t) for t in re.findall(rb'^PTS=([0-9.eE+-]+)',p.stderr,re.M)]
    if len(pts)!=len(imagens) or not all(map(math.isfinite,pts)):
        raise ValueError('Não foi possível ler os tempos dos quadros do MP4.')
    return list(zip(pts,imagens)), p.stderr


def _amostras(path, avisos):
    if not isinstance(path,(Path,str)) or str(path).startswith(('//','\\\\')) or '://' in str(path):
        raise ValueError('Informe um MP4 local.')
    local = Path(path)
    if not local.is_absolute():
        import filme
        local = filme.recurso(str(path),('.mp4',))
    if (local.suffix.lower()!='.mp4' or local.resolve()!=local or not local.is_file()
            or not 0<local.stat().st_size<=64*1024**3):
        raise ValueError('Informe um MP4 local de até 64 GiB, sem redirecionamentos.')
    prazo = time.monotonic()+_SEGUNDOS
    with local.open('rb',buffering=0) as fonte:
        if fonte.read(12)[4:8]!=b'ftyp':
            raise ValueError('Assinatura de contêiner MP4 ausente.')
        inicial, log = _janela(fonte,0.,prazo)
        if not inicial:
            raise ValueError('O MP4 não contém imagens decodificáveis.')
        dur = re.search(rb'^  Duration: (\d+):(\d+):([\d.]+)',log,re.M)
        linhas = log.split(b'Stream mapping:',1)[0].splitlines()
        linha = next((l for l in linhas if l.startswith(b'  Stream #') and b'Video: ' in l
                      and b'attached pic' not in l),b'')
        tam = re.search(rb'\b([1-9]\d*)x([1-9]\d*)\b',linha)
        tx = re.search(rb'([\d.]+) fps',linha)
        if not (dur and tam):
            raise ValueError('Não consegui confirmar o tamanho e a duração do vídeo.')
        segundos = int(dur[1])*3600+int(dur[2])*60+float(dur[3])
        fps = float(tx[1]) if tx else 0.
        if not 0<=segundos<=86400 or not 0<=fps<=10000:
            raise ValueError('Confira os tempos do vídeo.')
        meta = dict(largura=int(tam[1]),altura=int(tam[2]),fps=fps or None,duracao_s=segundos)
        lotes = [inicial]
        if len(inicial)==_LOTE and segundos>0:
            # Em vídeos curtos, leia as imagens consecutivas. Nos demais distribua
            # janelas, incluindo o final, sem confundir a distância entre elas com cortes.
            intervalo = _LOTE/(fps or 30)
            if segundos<=intervalo*_JANELAS:
                inicios = [i*intervalo for i in range(1,_JANELAS) if i*intervalo+.005<segundos]
            else:
                inicios = np.linspace(0,segundos-intervalo,_JANELAS)[1:]
            for inicio in inicios:
                try:
                    lote,_ = _janela(fonte,float(inicio),prazo)
                except (TimeoutError,subprocess.TimeoutExpired):
                    avisos.append('Amostragem parcial por tempo. Revise as partes ausentes do vídeo.')
                    break
                if not lote:
                    avisos.append(f'Sem imagem na busca a {inicio:.3f} s. Confira onde a trilha de vídeo termina.')
                    break
                lotes.append(lote)
    return meta,lotes


def _medir(m,lotes,cortes,avisos):
    luz,contraste,passos,cores,saltos = [],[],[],[],[]
    ocorrencias = {k:[] for k in ('escuro','claro','pulso','troca_cor','troca_luz','salto','deslocamento')}
    ant = ant2 = anterior_cinza = None
    repetidos = pares = ignorados = 0
    intervalos = []
    for lote in lotes:
        if ant is not None and (not m['fps'] or abs((lote[0][0]-ant[0])*m['fps']-1)>.25):
            ant = ant2 = None
        intervalos.append([round(lote[0][0],4),round(lote[-1][0],4)])
        for t,img in lote:
            cinza = cv.cvtColor(img,cv.COLOR_RGB2GRAY)
            y,s = cv.meanStdDev(cinza)
            luz.append(float(y[0,0]))
            contraste.append(float(s[0,0]))
            tom = np.array(cv.mean(img)[:3])
            tom -= tom.mean()
            if luz[-1]<9 and contraste[-1]<10:
                ocorrencias['escuro'].append(t)
            if luz[-1]>246 and contraste[-1]<10:
                ocorrencias['claro'].append(t)
            if ant is not None and bisect_right(cortes,ant[0]+1e-5)!=bisect_right(cortes,t+1e-5):
                ant = ant2 = None
                ignorados += 1
            if ant is not None:
                pares += 1
                passo = float(cv.absdiff(img,ant[1]).mean())
                cor = float(np.abs(tom-ant[2]).max())
                passos.append(passo)
                cores.append(cor)
                repetidos += passo<.65
                if passo>60:
                    ocorrencias['salto'].append(t)
                if cor>40:
                    ocorrencias['troca_cor'].append(t)
                if abs(luz[-1]-luz[-2])>38:
                    ocorrencias['troca_luz'].append(t)
                if ant2 is not None and passo>28 and passos[-2]>28 and cv.absdiff(img,ant2[1]).mean()<passo*.35:
                    ocorrencias['pulso'].append(ant[0])
                if passo>4 and min(contraste[-2:])>12:
                    (dx,dy),conf = cv.phaseCorrelate(anterior_cinza.astype('f'),cinza.astype('f'))
                    if conf>.32 and math.isfinite(dx+dy):
                        fracao = math.hypot(dx/_W,dy/_H)
                        saltos.append(fracao)
                        if fracao>.17:
                            ocorrencias['deslocamento'].append(t)
            ant2,ant = ant,(t,img,tom)
            anterior_cinza = cinza
    m.update(amostras=len(luz),janelas_s=intervalos,pares=pares,cortes_descontados=ignorados,
             luz_min_media_max=[round(float(v),2) for v in (min(luz),np.mean(luz),max(luz))],
             contraste_mediano=round(float(np.median(contraste)),2),
             variacao_rgb_max=round(max(passos,default=0.),2),
             variacao_cromatica_max=round(max(cores,default=0.),2),
             deslocamento_max_pct=round(100*max(saltos),2) if saltos else None,
             pares_quase_iguais=int(repetidos),
             ocorrencias={k:dict(total=len(v),segundos=[round(t,4) for t in v[:5]])
                          for k,v in ocorrencias.items() if v})
    mensagens = dict(escuro='Imagem quase preta',claro='Imagem quase branca',
                     pulso='Pulso de um quadro',troca_cor='Mudança brusca de cor',
                     troca_luz='Mudança brusca de exposição',salto='Descontinuidade visual',
                     deslocamento='Grande deslocamento global estimado')
    for k,ts in ocorrencias.items():
        if ts:
            avisos.append(f'{mensagens[k]} em {ts[0]:.3f} s. Confira o efeito ou indique o corte se for intencional.')
    if pares>=4 and repetidos/pares>.8:
        avisos.append('Pouca variação entre imagens vizinhas. Confira se as pausas foram intencionais.')


def video(path,cortes=()) -> dict:
    """Até 96 miniaturas em 8 janelas. Cortes em segundos relativos ao MP4."""
    erros,avisos = [],[]
    m = dict(limites='Amostras de imagem sem identificar pessoas ou validar anatomia, continuidade entre '
                     'janelas, áudio ou integridade do arquivo inteiro. Revise rostos, mãos e intenção dos planos.')
    try:
        if cortes is None:
            cortes = ()
        if (not isinstance(cortes,(tuple,list,set)) or len(cortes)>3600 or
                any(isinstance(c,bool) or not isinstance(c,(int,float)) or not 0<=c<=86400 for c in cortes)):
            raise ValueError('Informe até 3600 cortes em segundos.')
        meta,lotes = _amostras(path,avisos)
        m.update(meta)
        _medir(m,lotes,sorted(set(cortes)),avisos)
    except (TimeoutError,subprocess.TimeoutExpired):
        erros.append('Não foi possível decodificar a primeira amostra em 15 s. Verifique o vídeo e tente novamente.')
    except (OSError,RuntimeError):
        erros.append('Não consegui acessar o MP4 local ou iniciar o FFmpeg.')
    except ValueError as exc:
        erros.append(str(exc))
    return dict(erros=erros,alertas=avisos,metricas=m)


_OSSOS = (('pelvis','chest'),)+tuple(
    (a+'_'+s,b+'_'+s) for s in ('l','r')
    for a,b in (('shoulder','elbow'),('elbow','wrist'),('hip','knee'),('knee','ankle')))
_AVISOS = dict(
    proporcoes='medida de um segmento varia mais de 18% da mediana. Confira as juntas',
    salto_corporal='deslocamento brusco do corpo. Confira a captura ou o impacto',
    piso='pé abaixo do chão em mais de 5 cm. Confira a origem da cena',
    ausente='nenhum pixel visível. Confira a oclusão ou a saída de cena',
    cabeca_fora='centro da cabeça fora da tela. Confira o recorte',
    corpo_parcial='parte do esqueleto fora do quadro. Confira a composição',
    pequeno='personagem distante. Confira se os gestos continuam legíveis',
    salto_projetado='grande deslocamento na tela. Reveja a câmera e os cortes',
    figurino='mudança de paleta ou topologia. Confira o figurino do personagem',
    regiao_torax='mudança de cor na região do tórax. Confira luz, tecido e oclusões')


class Cena3D:
    """Uma instância por render. Quadros e tempos no relatório são relativos ao trecho."""

    def __init__(self,dados,inicio,fim,cortes,dimensoes=None):
        from captura3d import JUNTAS
        self.fps = float(dados['fps'])
        self.cortes = {math.ceil(t*self.fps-1e-7) for t in cortes}
        self.indice = 0
        self.total = fim-inicio
        self.dimensoes = dimensoes
        self.juntas = JUNTAS
        self.atores = []
        self.paletas = {}
        self.anteriores = {}
        self.pontos = []
        for j in range(len(dados['quadros'][0])):
            pts = np.asarray([[q[j][k] for k in JUNTAS] for q in dados['quadros'][inicio:fim]],float)
            if not np.isfinite(pts).all():
                raise ValueError(f'Ator {j} com articulação inválida.')
            self.pontos.append(pts)
            ator = dict(ator=j,quadros_visiveis=0,maior_ausencia_s=0.,ocorrencias={},
                        variacao_segmento_max_pct=0.,salto_tela_max_pct=0.,juntas_no_quadro_pct=0.)
            self.atores.append(ator)
            # Um segmento essencial nulo quebra o rig. Proporções estilizadas e
            # alongamentos de ação são apenas sinais para o animador.
            vetores = np.stack([pts[:,JUNTAS.index(b)]-pts[:,JUNTAS.index(a)] for a,b in _OSSOS],axis=1)
            medidas = np.linalg.norm(vetores,axis=2)
            nulos = np.argwhere(medidas<1e-6)
            if nulos.size:
                n,k = nulos[0]
                a,b = _OSSOS[k]
                raise ValueError(f'Ator {j}, quadro {inicio+n}: segmento {a}–{b} de comprimento zero.')
            variacao = np.max(abs(medidas/np.median(medidas,axis=0)-1),axis=1)
            ator['variacao_segmento_max_pct'] = round(float(variacao.max())*100,2)
            abaixo = np.min(pts[:,[JUNTAS.index(k) for k in ('ankle_l','ankle_r','toe_l','toe_r')],1],axis=1)
            passo = np.linalg.norm(np.diff(pts[:,JUNTAS.index('pelvis')],axis=0),axis=1)*self.fps
            for n in np.flatnonzero(variacao>.18):
                self._marcar(j,'proporcoes',int(n))
            for n in np.flatnonzero(abaixo<-.05):
                self._marcar(j,'piso',int(n))
            for n in np.flatnonzero(passo>14)+1:
                if n not in self.cortes:
                    self._marcar(j,'salto_corporal',int(n))
        self.ausencias = [0]*len(self.atores)

    def _marcar(self,j,motivo,n):
        item = self.atores[j]['ocorrencias'].setdefault(motivo,dict(total=0,segundos=[]))
        item['total'] += 1
        if len(item['segundos'])<5:
            item['segundos'].append(round(n/self.fps,4))

    def malhas(self,meshes):
        """Antes da rasterização, rejeite vértices inválidos e faces sem índice."""
        if len(meshes)<len(self.atores):
            raise ValueError('O quadro não tem uma malha por ator.')
        for j,(v,tri,cor) in enumerate(meshes):
            if (v.ndim!=2 or v.shape[1]!=3 or not len(v) or not np.isfinite(v).all()
                    or tri.ndim!=2 or tri.shape[1]!=3 or not len(tri) or tri.dtype.kind not in 'iu'
                    or tri.min()<0 or tri.max()>=len(v) or cor.shape!=(len(tri),) or cor.dtype.kind not in 'iu'):
                raise ValueError(f'Malha {j} inválida no quadro {self.indice}.')
            if j<len(self.atores):
                assinatura = blake2s(np.ascontiguousarray(tri),digest_size=16)
                assinatura.update(np.ascontiguousarray(cor))
                chave = (len(v),assinatura.digest())
                if self.paletas.setdefault(j,chave)!=chave:
                    self._marcar(j,'figurino',self.indice)

    def quadro(self,cam,visiveis,img):
        n = self.indice
        if (len(visiveis)!=len(self.atores) or img.dtype!=np.uint8 or img.ndim!=3 or img.shape[2]!=3
                or (self.dimensoes is not None and img.shape[1::-1]!=self.dimensoes)):
            raise ValueError(f'Imagem ou visibilidade inválida no quadro {n}.')
        if n in self.cortes:
            self.anteriores.clear()
        for j,ator in enumerate(self.atores):
            p = cam.project(self.pontos[j][n])
            if not np.isfinite(p).all():
                raise ValueError(f'Projeção inválida do ator {j} no quadro {n}.')
            xy = p[:,:2]/[cam.w,cam.h]
            dentro = (p[:,2]>.045)&np.all((xy>=0)&(xy<1),axis=1)
            ator['juntas_no_quadro_pct'] += 100*float(dentro.mean())/self.total
            if not visiveis[j]:
                self._marcar(j,'ausente',n)
                self.ausencias[j] += 1
                ator['maior_ausencia_s'] = max(ator['maior_ausencia_s'],self.ausencias[j]/self.fps)
                self.anteriores.pop(j,None)
                continue
            ator['quadros_visiveis'] += 1
            self.ausencias[j] = 0
            if not dentro[self.juntas.index('head')]:
                self._marcar(j,'cabeca_fora',n)
            if not dentro.all():
                self._marcar(j,'corpo_parcial',n)
            if dentro.all() and np.ptp(xy,axis=0).max()<.10:
                self._marcar(j,'pequeno',n)
            torax = self.juntas.index('chest')
            pelve = self.juntas.index('pelvis')
            centro = .65*xy[torax]+.35*xy[pelve]
            tom = None
            if dentro[torax] and dentro[pelve]:
                h,w = img.shape[:2]
                x,y = np.rint(centro*[w-1,h-1]).astype(int)
                r = max(1,min(24,int(np.linalg.norm((xy[torax]-xy[pelve])*[w,h])*.10)))
                area = img[max(0,y-r):y+r+1,max(0,x-r):x+r+1]
                tom = np.array(cv.mean(area)[:3])
            if j in self.anteriores:
                ant,mask,cor = self.anteriores[j]
                validas = mask & dentro
                if validas.sum()>=3:
                    d = float(np.linalg.norm(np.median(xy[validas]-ant[validas],axis=0)))
                    ator['salto_tela_max_pct'] = max(ator['salto_tela_max_pct'],round(100*d,2))
                    if d>.18:
                        self._marcar(j,'salto_projetado',n)
                if cor is not None and tom is not None and np.abs(cor-tom).mean()>60:
                    self._marcar(j,'regiao_torax',n)
            self.anteriores[j] = (xy,dentro,tom)
        self.indice += 1

    def finalizar(self,path,cortes):
        if self.indice!=self.total:
            raise ValueError('Quantidade de quadros 3D incompleta.')
        if not any(a['quadros_visiveis'] for a in self.atores):
            raise ValueError('A câmera não viu nenhum personagem. Corrija o enquadramento.')
        resultado = video(path,cortes)
        if resultado['erros']:
            raise ValueError(' '.join(resultado['erros']))
        m = resultado['metricas']
        if self.dimensoes is not None:
            if (m['largura'],m['altura'])!=self.dimensoes:
                raise ValueError('A resolução gravada não corresponde à câmera 3D.')
            if abs(m['duracao_s']-self.total/self.fps)>.011 or (m['fps'] and abs(m['fps']-self.fps)>.02):
                raise ValueError('Duração ou cadência gravada diferente da filmagem 3D.')
            if self.total<=_LOTE and m['amostras']!=self.total:
                raise ValueError('O MP4 não contém todos os quadros do trecho curto.')
        for ator in self.atores:
            for k in ('juntas_no_quadro_pct','maior_ausencia_s'):
                ator[k] = round(ator[k],4)
            for k,item in ator['ocorrencias'].items():
                resultado['alertas'].append(f"Ator {ator['ator']} em {item['segundos'][0]:.3f} s: {_AVISOS[k]}.")
        resultado['metricas'] = dict(quadros=self.total,atores=self.atores,video=resultado['metricas'],
            limites='Visibilidade por pixel antes da redução e dos efeitos finais. Enquadramento por juntas. '
                    'Continuidade do figurino por faces e cores da malha. A região do tórax pode incluir '
                    'outros objetos. Isso não confirma a identidade ou a expressão do personagem.')
        return resultado
