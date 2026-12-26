"""Detecção de ataques da trilha e ajuste dos cortes em quadros inteiros."""
from bisect import bisect_left, bisect_right
import math
import subprocess

import numpy as np

from filme import AUDIOS, Filme, recurso
import midia


def _ataques(arquivo, total):
    # Mesmo loop da montagem. Até 30 minutos, PCM mono de 8 kHz ocupa 28,8 MB.
    cmd=midia.BASE+['-stream_loop','-1',*midia.entrada(arquivo),'-map','0:a:0',
                    '-t',str(total),'-ac','1','-ar','8000','-f','s16le','pipe:1']
    try:
        out=subprocess.run(cmd,timeout=max(40,total*.2),capture_output=True,creationflags=midia.FLAGS)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Tempo excedido na leitura da trilha.') from exc
    if out.returncode or not out.stdout:
        raise ValueError('Não foi possível decodificar a trilha de áudio.')
    pcm=np.frombuffer(out.stdout,dtype='<i2')
    if len(pcm)<8000:
        return [],None
    # Fluxo espectral positivo, janelas de 32 ms avançando 10 ms. Calcular
    # em blocos limita o uso de memória independentemente da duração.
    frames=np.lib.stride_tricks.sliding_window_view(pcm,256)[::80]
    janela=np.hanning(256).astype(np.float32)/32768
    curva=np.zeros(len(frames))
    anterior=np.zeros(129)
    for i in range(0,len(frames),512):
        espectro=np.log1p(np.abs(np.fft.rfft(frames[i:i+512]*janela)))
        dif=np.diff(espectro,axis=0,prepend=anterior[None,:])
        anterior=espectro[-1]
        curva[i:i+len(dif)]=np.maximum(dif,0).sum(axis=1)
    curva[:3]=0
    # Suprimir componentes estacionários e selecionar máximos locais.
    media=np.convolve(curva,np.ones(23)/23,'same')
    sinal=np.maximum(0,curva-1.35*media)
    picos=np.flatnonzero((sinal>max(.08,.04*sinal.max(),np.percentile(sinal,75))) &
                         (sinal>=np.roll(sinal,1)) & (sinal>np.roll(sinal,-1)))
    forca=np.zeros(len(sinal))
    for p in picos[np.argsort(-sinal[picos])]:
        if not forca[max(0,p-13):p+14].any():
            forca[p]=np.sqrt(sinal[p])
    if np.count_nonzero(forca)<3:
        return [],None
    # Autocorrelação com tolerância de alguns centésimos nos ataques.
    pulso=np.convolve(forca,[.25,.62,1,.62,.25],'same')
    potencia=np.sum(pulso**2)
    ac=np.array([np.sum(pulso[:-k]*pulso[k:])/potencia for k in range(1,min(len(pulso),110))])
    passo=int(np.argmax(ac[30:])+31)
    if ac[passo-1]<.16:
        return [],None
    # Só alinhar a ataques realmente ouvidos. A fase dominante evita
    # confundir subdivisões fracas com batidas fortes.
    pos=np.flatnonzero(forca)
    viz=np.zeros(len(pulso))
    for atraso in range(passo-3,passo+4):
        if atraso>=len(viz):
            continue
        viz[atraso:]+=pulso[:-atraso]
        viz[:-atraso]+=pulso[atraso:]
    fortes=pos[viz[pos]>.15*np.median(forca[pos])]
    if len(fortes)<3:
        return [],None
    dist=np.diff(fortes)
    validos=dist[np.abs(dist-passo)<=4]
    periodo=float(np.mean(validos)) if len(validos) else passo
    return [round((int(i)+2)/100,3) for i in fortes],round(6000/periodo,1)


def sincronizar(filme):
    if not filme.trilha:
        raise ValueError('Escolha uma trilha antes de sincronizar os cortes.')
    inicio,n,tr=filme.tempos()
    fps=filme.fps
    fim=inicio[-1]+n[-1]
    batidas,bpm=_ataques(recurso(filme.trilha,AUDIOS),fim/fps)
    rel=dict(bpm=bpm,batidas=len(batidas),ajustados=0,cortes=[])
    if not batidas:
        rel['aviso']='Sem pulsação confiável. Os cortes originais foram mantidos.'
        return filme,rel
    # Otimização global. A opção original em cada fronteira garante uma
    # solução inclusive em sequências de cenas muito curtas ou vídeos no fim.
    estados={0:(0.,[])}
    limites={}
    for i,cena in enumerate(filme.cenas):
        minimo=max(math.ceil(.1*fps),tr[i-1]+tr[i]+1)
        if cena.som_efeito:
            minimo=max(minimo,math.floor(cena.instante_efeito*fps)+1)
        minimo=min(n[i],minimo)
        maximo=180*fps
        video=cena.video()
        if video:
            if video not in limites:
                limites[video]=midia.sondar(video)['duracao']
            disponivel=(limites[video]-cena.inicio)*fps/cena.velocidade
            maximo=min(maximo,max(n[i],math.floor(disponivel+1e-6)))
        if i+1==len(n):
            opcoes={fim:(0.,None)}
        else:
            alvo=(inicio[i+1]+tr[i]/2)/fps
            janela=min(.5,45/bpm)
            opcoes={inicio[i+1]:(1.1,None)}
            for b in batidas[bisect_left(batidas,alvo-janela):bisect_right(batidas,alvo+janela)]:
                ponto=round(b*fps-tr[i]/2)
                custo=((b-alvo)/janela)**2
                if ponto not in opcoes or custo<opcoes[ponto][0]:
                    opcoes[ponto]=(custo,b)
        novos={}
        for ponto,(custo,batida) in opcoes.items():
            for a,(soma,caminho) in estados.items():
                tamanho=ponto-a+tr[i]
                if minimo<=tamanho<=maximo and (ponto not in novos or novos[ponto][0]>soma+custo):
                    novos[ponto]=(soma+custo,caminho+[(tamanho,ponto,batida)])
        estados=novos
    dados=filme.model_dump()
    for i,(quadros,ponto,batida) in enumerate(estados[fim][1]):
        if quadros!=n[i]:
            dados['cenas'][i]['duracao']=max(.1,quadros/fps)
        if i+1<len(n):
            rel['ajustados']+=int(inicio[i+1]!=ponto)
            rel['cortes'].append(dict(apos_cena=i+1,antes=round((inicio[i+1]+tr[i]/2)/fps,6),
                                      depois=round((ponto+tr[i]/2)/fps,6),batida=batida))
    return Filme.model_validate(dados),rel
