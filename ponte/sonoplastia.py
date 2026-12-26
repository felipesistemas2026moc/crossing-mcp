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
