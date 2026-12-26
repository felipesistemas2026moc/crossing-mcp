"""Audição de trechos e montagem de efeitos em uma linha do tempo estéreo a 48 kHz."""
import io
import math
import tempfile
from pathlib import Path
import wave

import numpy as np
from pydantic import Field

import filme as f
import midia
from estudio_som import _ffmpeg, HZ


class Efeito(f.Dados):
    fonte:f.Arquivo
    instante:float=Field(ge=0,lt=180)
    inicio:float=Field(default=0,ge=0,le=1800)
    duracao:float=Field(default=1,gt=0,le=30)
    ganho:f.Ganho=1.
    panoramica:float=Field(default=0,ge=-1,le=1,description='-1 à esquerda, 0 ao centro e 1 à direita.')


def ler(fonte,inicio,duracao,taxa,canais,video=False):
    arq=f.recurso(fonte,f.AUDIOS+(('.mp4',) if video else ()))
    args=[*midia.entrada(arq,inicio),'-map','0:a:0','-vn','-sn','-dn','-ac',str(canais),
          '-ar',str(taxa),'-t',str(duracao),'-c:a','pcm_s16le','-f','s16le','pipe:1']
    dados=_ffmpeg(args,20,'Não foi possível ler o áudio.',True)
    if not dados:raise ValueError('Trecho fora do áudio.')
    return dados


def ouvir(fonte,inicio,duracao):
    if not 0<=inicio<=1800 or not .05<=duracao<=12:
        raise ValueError('Use uma amostra de 0,05 a 12 segundos dentro do filme.')
    dados=ler(fonte,inicio,duracao,24000,1,True)
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setparams((1,2,24000,0,'NONE','NONE'))
        w.writeframes(dados)
    return buf.getvalue()


def montar(duracao,eventos):
    if not .1<=duracao<=180 or not 1<=len(eventos)<=60 or sum(e.duracao for e in eventos)>240:
        raise ValueError('Use 0,1 a 180 s, até 60 eventos e até 240 s somados nos recortes.')
    n=round(duracao*HZ)
    if any(round(e.instante*HZ)>=n for e in eventos):
        raise ValueError('Efeito fora da faixa.')
    amostras=np.zeros((n,2),np.float32)
    for e in eventos:
        i=round(e.instante*HZ)
        dados=ler(e.fonte,e.inicio,e.duracao,HZ,2)
        a=np.frombuffer(dados,dtype='<i2').reshape(-1,2)[:n-i].astype(np.float32)
        # Suaviza só as bordas dos recortes, sem atenuar transientes internos.
        k=min(len(a)//2,96)
        if k:
            janela=np.linspace(0,1,k,dtype=np.float32)[:,None]
            a[:k]*=janela
            a[-k:]*=janela[::-1]
        pan=(1+e.panoramica)*math.pi/4
        a*=np.float32([math.cos(pan),math.sin(pan)])*(e.ganho*math.sqrt(2))
        amostras[i:i+len(a)]+=a
    pico=float(np.max(np.abs(amostras)))
    if pico<1:raise ValueError('Os eventos resultaram em silêncio.')
    ganho=min(1.,30500/pico)
    with tempfile.TemporaryDirectory(prefix='crossing-efeitos-') as tmp:
        saida=Path(tmp)/'efeitos.wav'
        with wave.open(str(saida),'wb') as w:
            w.setparams((2,2,HZ,0,'NONE','NONE'))
            for i in range(0,n,HZ):
                w.writeframes((amostras[i:i+HZ]*ganho).astype('<i2').tobytes())
        fonte=midia.publicar(saida,f.pasta('gerados')/('efeitos-'+f.uid()+'.wav'))
    return dict(fonte=fonte,duracao=n/HZ,quantidade=len(eventos),ganho_final=round(ganho,6))


def sonorizar_duelo(impactos:list[f.Arquivo],ar:list[f.Arquivo],piso:list[f.Arquivo],
                    tecido:list[f.Arquivo]|None=None,detritos:list[f.Arquivo]|None=None,
                    golpes:tuple[float,float,float,float,float]|None=None,inverter:bool=False) -> dict:
    """Crie efeitos estéreo de 9 s com sons enviados. Forneça pelo menos 2 impactos distintos e 1 arquivo para ar e piso. Use a fonte retornada em efeitos de criar_duelo. Não gera voz ou música."""
    from duelo import CONTATOS,tempo
    tempos=golpes or CONTATOS
    f.Cena(fonte='@duelo',duracao=9,elenco=('hana','vesper'),golpes_duelo=tempos).arquivo()
    if not 2<=len(impactos)<=5 or not 1<=len(ar)<=5 or not 1<=len(piso)<=5 or max(len(tecido or []),len(detritos or []))>5:
        raise ValueError('SOM_FONTES: envie de 2 a 5 impactos e de 1 a 5 sons de ar e piso. Até 5 para cada camada opcional.')
    # Mesmo áudio reimportado ou meramente renomeado não é uma segunda tomada.
    anteriores=[]
    for som in impactos:
        a=np.frombuffer(ler(som,0,.32,12000,1),dtype='<i2').astype(np.float32)
        if not len(a) or np.max(np.abs(a))<4:raise ValueError('SOM_SILENCIO: confirme a entrada de cada impacto.')
        vetor=np.zeros(3840,np.float32)
        vetor[:len(a)]=a/max(1,np.linalg.norm(a))
        if any(abs(vetor@b)>.995 for b in anteriores):
            raise ValueError('SOM_REPETIDO: use tomadas de impacto diferentes.')
        anteriores.append(vetor)
    eventos=[]
    marcas=[]
    def add(tipo,lista,i,t,g,pan,d):
        if not lista:return
        e=Efeito(fonte=lista[i%len(lista)],instante=max(0,t),ganho=g,panoramica=pan*(-1 if inverter else 1),duracao=d)
        eventos.append(e)
        marcas.append(dict(camada=tipo,**e.model_dump()))
    def instante(t):
        a,b=0.,9.
        for _ in range(24):
            x=(a+b)*.5
            if tempo(x,tempos)<t:a=x
            else:b=x
        return round((a+b)*.5,6)
    for i,t in enumerate(tempos):
        lado=1 if i%2 else -1
        add('tecido',tecido,i,t-.218,.28,.51*lado,.26)
        add('ar',ar,i,t-.136,.4,.38*lado,.22)
        add('contato',impactos,i,t,(.83,.64,.74,.89,1.)[i],.065*lado,.39)
        add('cauda',detritos,i,t+.083,.25,-.28*lado,.43)
    for i,t in enumerate((.38,.61,.85,1.09,2.05,3.81,3.92,6.09,6.28,6.64,6.94,7.89)):
        add('piso',piso,i,instante(t),.62 if i==7 else .31,(-1 if i%2 else 1)*.42,.3)
    r=montar(9.,eventos)
    return dict(**r,marcas=sorted(marcas,key=lambda e:e['instante']),golpes=tempos)
