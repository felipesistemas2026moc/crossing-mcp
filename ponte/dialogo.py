"""Dublagem por gravação. Cada personagem guarda curvas anteriores à mistura final."""
from __future__ import annotations

import base64
import binascii
import json
from pathlib import Path
import subprocess
import tempfile
from typing import Literal
import wave

import numpy as np
from pydantic import Field

import filme as f
import labial
import midia


HZ = 48000
MAX_FALAS = 60
MAX_SEG = 180
Emocao = Literal['natural','alegria','tristeza','surpresa','firmeza','medo','raiva','carinho']
# Ganho em dB no corpo da voz (230 Hz) e na presença (3,2 kHz).
_CORES = {'natural':(0,0),'alegria':(.2,1.4),'tristeza':(1.5,-1.8),'surpresa':(-.5,1.8),
          'firmeza':(1.2,.9),'medo':(-1.3,1.1),'raiva':(1.6,1.9),'carinho':(1.35,-.8)}


class Fala(f.Dados):
    ator: str = Field(min_length=1,max_length=60,description='Nome do ator, Lume ou Narrador.')
    audio: f.Arquivo
    texto: str = Field(min_length=1,max_length=500,description='Transcrição fiel desta gravação.')
    inicio: float|None = Field(default=None,ge=0,lt=MAX_SEG,description='Segundo absoluto. Omita para encadear.')
    pausa: float = Field(default=.2,ge=0,le=10,description='Segundos após a fala antes da próxima entrada automática.')
    ritmo: float = Field(default=1,ge=.75,le=1.35,description='Velocidade sem transposição de altura.')
    emocao: Emocao = 'natural'
    intensidade: float = Field(default=1,ge=0,le=1.5)
    volume: float = Field(default=1,gt=0,le=2)
    ajuste_labial: float = Field(default=0,ge=-.2,le=.2,description='Em segundos. Valores negativos adiantam a boca.')


class _Linha(Fala):
    inicio: float = Field(ge=0,lt=MAX_SEG)
    fim: float = Field(gt=0,le=MAX_SEG)
    curva: str = Field(min_length=4,max_length=8100)


class _Mapa(f.Dados):
    versao: Literal[1] = 1
    voz: f.Arquivo
    falas: list[_Linha] = Field(min_length=1,max_length=MAX_FALAS)


def _normal(nome):
    return nome.strip().casefold()


def _gravar_pcm(item):
    arq = f.recurso(item.audio,f.AUDIOS)
    if arq.stat().st_size>64*1024**2:
        raise ValueError('Use gravações de até 64 MiB por fala.')
    graves,agudos = _CORES[item.emocao]
    af = []
    if item.ritmo!=1:
        af.append(f'atempo={item.ritmo:.6f}')
    for centro,ganho in ((230,graves),(3200,agudos)):
        if ganho and item.intensidade:
            af.append(f'equalizer=f={centro}:t=q:w=1:g={ganho*item.intensidade:.5f}')
    cmd = [*midia.BASE,'-threads','1','-protocol_whitelist','fd','-f',midia.FORMATOS[arq.suffix.lower()]]
    if arq.suffix.lower()=='.m4a':
        cmd += ['-enable_drefs','0','-use_absolute_path','0']
    cmd += ['-i','fd:','-map','0:a:0','-vn','-sn','-dn','-t','30.1','-ac','1','-ar',str(HZ)]
    if af:
        cmd += ['-af',','.join(af)]
    try:
        with arq.open('rb') as src:
            r = subprocess.run(cmd+['-f','f32le','pipe:1'],stdin=src,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,timeout=18,check=True,creationflags=midia.FLAGS)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError(f'Não consegui decodificar a fala de {item.ator}.') from exc
    pcm = np.frombuffer(r.stdout,'<f4').copy()
    if not HZ//20<=len(pcm)<=30*HZ or not np.isfinite(pcm).all():
        raise ValueError('Cada fala deve durar de 0,05 a 30 segundos após ajustar o ritmo.')
    # Rampa curta de 4 ms em cada borda evita estalos entre tomadas.
    curva = np.linspace(0,1,192,dtype=np.float32)
    pcm[:192] *= curva
    pcm[-192:] *= curva[::-1]
    if np.max(np.abs(pcm))<.001:
        raise ValueError(f'Gravação sem sinal audível para {item.ator}.')
    return pcm


def _medir(pcm):
    # Energia e articulação das consoantes em passos de 10 ms, por voz isolada.
    x = np.pad(pcm,(0,-len(pcm)%480)).reshape(-1,480)
    x = x-x.mean(axis=1,keepdims=True)
    rms = np.sqrt((x*x).mean(axis=1))
    alto = max(.004,float(np.percentile(rms,94)),float(rms.max())*.12)
    baixo = max(.0006,min(alto*.13,float(np.percentile(rms,12))*1.4))
    energia = np.clip((rms-baixo)/(alto-baixo),0,1)**.59
    timbre = np.clip(3*np.sqrt((np.diff(x,axis=1)**2).mean(axis=1))/(rms+.001),0,1)
    def alisar(v):
        return np.convolve(np.pad(v,(2,2)),[.08,.24,.36,.24,.08],'valid')
    valores = np.stack((alisar(energia),alisar(timbre)),axis=1)
    return base64.b64encode(np.rint(255*valores).astype(np.uint8).tobytes()).decode('ascii')


def _ler_curva(linha):
    try:
        dados = base64.b64decode(linha.curva,validate=True)
    except (binascii.Error,ValueError) as exc:
        raise ValueError('Curva de dublagem inválida.') from exc
    if (len(dados)%2 or not dados or linha.fim<=linha.inicio or
            abs(len(dados)/2-100*(linha.fim-linha.inicio))>1.01):
        raise ValueError('Duração da fala e curva labial incompatíveis.')
    return np.frombuffer(dados,np.uint8).reshape(-1,2).T.astype(np.float32)/255


def _palavras(linha,energia):
    # Distribui as palavras pelo tempo de voz ativa. Silêncio real permanece fechado.
    tokens = linha.texto.split()
    massa = np.where(energia>.075,np.sqrt(energia),0.)
    if not massa.any():
        return []
    pesos = [max(1.,sum(labial.FORMAS[s][3] for s in labial.visemas(token))) for token in tokens]
    acumulada = np.cumsum(massa,dtype=np.float64)
    cortes = np.r_[0,np.cumsum(pesos)]*acumulada[-1]/sum(pesos)
    a = np.searchsorted(acumulada,cortes[:-1],side='right')
    b = np.searchsorted(acumulada,cortes[1:])+1
    fim = linha.fim-linha.inicio
    return [dict(texto=token,inicio=float(u)/100,fim=min(fim,float(v)/100))
            for token,u,v in zip(tokens,a,b) if u<v and u/100<fim]


def _tempo(s):
    m,ms = divmod(round(s*1000),1000)
    minutos,seg = divmod(m,60)
    return f'00:{minutos:02d}:{seg:02d},{ms:03d}'


def _legendas(linhas):
    # Um SRT sem blocos concorrentes. Em interrupções, as duas réplicas
    # compartilham o intervalo em que são ouvidas.
    trechos = []
    for linha in linhas:
        palavras = _palavras(linha,_ler_curva(linha)[0])
        if not palavras:
            continue
        for i in range(0,len(palavras),8):
            lote = palavras[i:i+8]
            trecho = ' '.join(p['texto'] for p in lote)
            trechos.append((linha.inicio+lote[0]['inicio'],linha.inicio+lote[-1]['fim'],trecho))
    grupos = []
    for a,b,texto in sorted(trechos):
        if grupos and a<grupos[-1][1]-.011:
            grupos[-1][1] = max(b,grupos[-1][1])
            grupos[-1][2] += '\n'+texto
        else:
            inicio = max(a,grupos[-1][1]) if grupos else a
            if b-inicio>=.001:
                grupos.append([inicio,b,texto])
    return ''.join(f'{i}\n{_tempo(a)} --> {_tempo(b)}\n{s}\n\n' for i,(a,b,s) in enumerate(grupos,1))


class _Pista:
    def __init__(self,mapa):
        self.vozes = []
        for linha in mapa.falas:
            energia,agudos = _ler_curva(linha)
            fala = labial.Fala.de_curvas(energia,agudos,_palavras(linha,energia))
            self.vozes.append((linha,fala))

    def boca(self,t):
        elenco = {}
        for linha,fala in self.vozes:
            u = t-linha.inicio-linha.ajuste_labial
            duracao = linha.fim-linha.inicio
            if not 0<=u<duracao:
                continue
            vis = fala.boca(u)
            # Entrada e saída suaves do gesto, sem alterar os tempos das sílabas.
            r = min(1.,u/.105,(duracao-u)/.145)
            peso = linha.intensidade*r*r*(3-2*r)
            nome = _normal(linha.ator)
            # O ajuste de latência pode aproximar duas falas do mesmo ator.
            # Preserve a articulação audível se a outra ainda estiver em silêncio.
            anterior = elenco.get(nome)
            if anterior is None or (vis.visema!='repouso',vis.energia)>=(anterior.visema!='repouso',anterior.energia):
                elenco[nome] = labial.Boca(vis.abertura,vis.largura,vis.dentes,vis.energia,vis.visema,
                                           linha.emocao,peso)
        return labial.Boca(elenco=elenco)


def ler(plano):
    arquivo = f.recurso(plano.dialogo,('.json',))
    if arquivo.stat().st_size>1024**2:
        raise ValueError('Mapa de dublagem acima do limite.')
    mapa = _Mapa.model_validate_json(arquivo.read_bytes())
    if mapa.voz!=plano.voz:
        return None
    return _Pista(mapa)


def _elenco(plano):
    nomes = {'narrador'}
    for cena in plano.cenas:
        if cena.fonte=='@apresentador':
            nomes.add('lume')
        if cena.fonte=='@anime':
            cena_nomes = [_normal(a.nome) for a in (cena.anime or f.Anime()).atores]
            if len(set(cena_nomes))!=len(cena_nomes):
                raise ValueError('Use nomes diferentes para os atores de cada cena.')
            nomes.update(cena_nomes)
    return nomes


def montar(projeto:f.Id,falas:list[Fala],legendas:bool=True) -> dict:
    """Monta uma nova revisão com diálogo em 48 kHz e curvas de fala por personagem."""
    if not 1<=len(falas)<=MAX_FALAS:
        raise ValueError('Envie de 1 a 60 falas.')
    itens = [Fala.model_validate(v) for v in falas]
    plano,_ = f.abrir(projeto)
    nomes = _elenco(plano)
    duracao = min(MAX_SEG,plano.resumo()['quadros']/plano.fps)
    mix = np.zeros(round(duracao*HZ),np.float32)
    linhas,avisos = [],[]
    proxima = usados = 0
    for item in itens:
        nome = _normal(item.ator)
        if len(nomes)>1 and nome not in nomes:
            raise ValueError(f'Ator ausente no projeto: {item.ator}. Para voz em off, use Narrador.')
        if '-->' in item.texto or '<' in item.texto or '>' in item.texto:
            raise ValueError('Use texto simples na fala, sem tags ou intervalos SRT.')
        pcm = _gravar_pcm(item)
        inicio = round(item.inicio*HZ) if item.inicio is not None else proxima
        fim = inicio+len(pcm)
        usados += len(pcm)
        if fim>len(mix) or usados>240*HZ:
            raise ValueError(f'A fala de {item.ator} excede o filme ou o limite de dublagem. Ajuste início, pausa ou ritmo.')
        for outra in linhas:
            if inicio<round(outra.fim*HZ) and fim>round(outra.inicio*HZ):
                if nome==_normal(outra.ator):
                    raise ValueError('A mesma pessoa não pode ter duas falas simultâneas.')
                if not avisos:
                    avisos.append('Há vozes sobrepostas. As curvas da boca são independentes. Confira a legibilidade das legendas.')
        mix[inicio:fim] += pcm*item.volume
        proxima = max(proxima,fim+round(item.pausa*HZ))
        linhas.append(_Linha(**{**item.model_dump(),'inicio':inicio/HZ,'fim':fim/HZ,'curva':_medir(pcm)}))
    linhas.sort(key=lambda l:l.inicio)
    fim_mix = round(max(l.fim for l in linhas)*HZ)
    mix = mix[:fim_mix]
    pico = float(np.max(np.abs(mix)))
    if pico<.0001:
        raise ValueError('A mistura ficou inaudível.')
    ganho = min(1.,.92/pico)
    if ganho<1:
        avisos.append('Pico ajustado na mistura para evitar distorção.')
    nome = 'dialogo-'+f.uid()
    gerados = f.pasta('gerados')
    criados = []
    try:
        with tempfile.TemporaryDirectory(prefix='Crossing-dialogo-') as d:
            pasta = Path(d)
            def salvar(arq):
                alvo = gerados/arq.name
                midia.publicar(arq,alvo)
                criados.append(alvo)
                return 'gerados/'+alvo.name
            wav = pasta/(nome+'.wav')
            with wave.open(str(wav),'wb') as out:
                out.setparams((1,2,HZ,0,'NONE','NONE'))
                out.writeframes(np.rint(mix*(32767*ganho)).astype('<i2').tobytes())
            voz = salvar(wav)
            mapa = _Mapa(voz=voz,falas=linhas)
            arquivo = pasta/(nome+'.json')
            arquivo.write_text(mapa.model_dump_json(),encoding='utf-8')
            dialogo = salvar(arquivo)
            legenda = None
            if legendas:
                srt = pasta/(nome+'.srt')
                texto = _legendas(linhas)
                if not texto:
                    raise ValueError('Não há voz ativa para sincronizar legendas.')
                srt.write_text(texto,encoding='utf-8')
                from desktop import projects
                projects._srt(srt)
                legenda = salvar(srt)
            dados = plano.model_dump()
            dados.update(voz=voz,inicio_voz=0,volume_voz=1,legendas=legenda,dialogo=dialogo)
            revisao = f.salvar(f.Filme.model_validate(dados),projeto)
    except BaseException:
        for alvo in criados:
            alvo.unlink(missing_ok=True)
        raise
    return dict(**revisao,voz=voz,dialogo=dialogo,legendas=legenda,avisos=avisos,
                duracao_dialogo=fim_mix/HZ,ganho=round(ganho,5),
                falas=[l.model_dump(exclude={'curva'}) for l in linhas])
