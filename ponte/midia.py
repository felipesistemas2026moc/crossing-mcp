"""Fontes permitidas, leitura de clipes, voz local e mistura em 48 kHz."""
import inspect
from itertools import groupby
import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import wave
from xml.sax.saxutils import escape

import imageio_ffmpeg
import numpy as np
from desktop import engine
from filme import AUDIOS, HOME, pasta, recurso, uid
import interpretacao as fala

EXE = imageio_ffmpeg.get_ffmpeg_exe()
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
BASE = [EXE, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror']
# Não permitir playlists, redirecionamentos ou protocolos de rede em mídia local.
FORMATOS={'.mov':'mov','.mp4':'mov','.m4a':'mov','.webm':'matroska','.mkv':'matroska',
          '.wav':'wav','.ogg':'ogg','.opus':'ogg','.mp3':'mp3','.aac':'aac','.flac':'flac'}


def entrada(f, inicio=0.):
    return ['-protocol_whitelist','file','-f',FORMATOS[f.suffix.lower()],'-ss',str(inicio),'-i',str(f)]


def sondar(f):
    p = subprocess.run([EXE,'-hide_banner','-nostdin',*entrada(f)],stdin=subprocess.DEVNULL,
                       capture_output=True,timeout=25,creationflags=FLAGS)
    txt=p.stderr.decode('utf-8','replace')
    dur=re.search(r'Duration: (\d+):(\d+):([\d.]+)',txt)
    video=next((l for l in txt.splitlines() if 'Video: ' in l and 'attached pic' not in l),'')
    size=re.search(r'\b([1-9]\d+)x([1-9]\d+)\b',video)
    if not dur or not size or int(size[1])*int(size[2])>8192*4320:
        raise ValueError(f'Não consegui ler um vídeo válido em {f.name}.')
    return dict(duracao=int(dur[1])*3600+int(dur[2])*60+float(dur[3]),
                largura=int(size[1]),altura=int(size[2]),audio='Audio: ' in txt)


def publicar(src,dst):
    if shutil.disk_usage(dst.parent).free<src.stat().st_size+20*1024**2:
        raise OSError('Espaço insuficiente para salvar o resultado.')
    with src.open('rb') as origem, dst.open('xb') as saida:
        try:
            shutil.copyfileobj(origem,saida,1024*1024)
        except BaseException:
            saida.close()
            dst.unlink(missing_ok=True)
            raise
    return dst.relative_to(HOME).as_posix()


class Clipe:
    def __init__(self,c,w,h,fps,quadros,primeiro=0,amostra=False):
        self.w,self.h,self.proximo=w,h,primeiro
        fit = (f'scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}'
               if c.ajuste=='preencher' else
               f'scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2')
        vf=f'setpts=(PTS-STARTPTS)/{c.velocidade},fps={fps}:round=near,tpad=stop_mode=clone:stop_duration=0.09,{fit},setsar=1'
        cmd=BASE+['-threads','2',*entrada(c.video(),c.inicio+primeiro*c.velocidade/fps),
                  '-map','0:v:0','-an','-vf',vf,'-frames:v',str(1 if amostra else quadros-primeiro),
                  '-pix_fmt','rgb24','-f','rawvideo','pipe:1']
        self.p=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,creationflags=FLAGS)

    def ler(self,n):
        if n!=self.proximo:
            raise ValueError('O clipe deve ser decodificado na ordem da linha do tempo.')
        buf=self.p.stdout.read(self.w*self.h*3)
        if len(buf)!=self.w*self.h*3:
            raise ValueError('Clipe incompleto. Confira a entrada, a velocidade e a duração do trecho.')
        self.proximo+=1
        return np.frombuffer(buf,dtype=np.uint8).reshape(self.h,self.w,3)

    def fechar(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.stdout.close()
        self.p.wait()


def audio(filme,folder,info,cancel):
    starts,counts,overlap=filme.tempos()
    fps=filme.fps
    total=(starts[-1]+counts[-1])/fps
    amostras=(starts[-1]+counts[-1])*(48000//fps)
    limite=amostras*4+65536
    if shutil.disk_usage(folder).free<limite+20*1024**2:raise OSError('Espaço insuficiente para o áudio.')
    cmd=BASE+['-filter_complex_threads','1']
    filtros=[]
    def faixa(path,ganho,inicio,vel,seg,atraso,entrada_s,saida_s,loop=False):
        if not ganho:
            return
        if seg<=0:
            raise ValueError('Início de áudio fora do trecho exibido.')
        if loop:
            cmd.extend(['-stream_loop','-1','-t',str(seg+.1)])
        cmd.extend(entrada(path,inicio))
        af=['aresample=48000','aformat=sample_fmts=fltp:channel_layouts=stereo','asetpts=PTS-STARTPTS']
        if vel!=1:
            af.extend([f'atempo={math.sqrt(vel):.9f}']*2)
        af.extend([f'atrim=end_sample={round(seg*48000)}','asetpts=N/SR/TB',f'volume={ganho}'])
        if entrada_s:
            af.append(f'afade=t=in:d={entrada_s:.9f}')
        if saida_s:
            af.append(f'afade=t=out:st={max(0,seg-saida_s):.9f}:d={saida_s:.9f}')
        if atraso:
            af.append(f'adelay={round(atraso*48000)}S:all=1')
        i=len(filtros)
        filtros.append(f'[{i}:a:0]'+','.join(af)+f'[a{i}]')
        return f'[a{i}]'
    musica=voz=None
    for i,c in enumerate(filme.cenas):
        if i in info and info[i]['audio']:
            faixa(c.video(),c.som,c.inicio,c.velocidade,counts[i]/fps,starts[i]/fps,
                  overlap[i-1]/fps,overlap[i]/fps)
        if c.som_efeito:
            trecho=counts[i]/fps-c.instante_efeito
            faixa(recurso(c.som_efeito,AUDIOS),c.volume_efeito,0,1,trecho,
                  starts[i]/fps+c.instante_efeito,0,min(.012,trecho/2))
    if filme.trilha:
        musica=faixa(recurso(filme.trilha,AUDIOS),filme.volume_trilha,0,1,total,0,0,0,True)
    if filme.ambiente:
        faixa(recurso(filme.ambiente,AUDIOS),filme.volume_ambiente,0,1,total,0,0,0,True)
    if filme.voz:
        voz=faixa(recurso(filme.voz,AUDIOS),filme.volume_voz,0,1,total-filme.inicio_voz,filme.inicio_voz,0,0)
    if not filtros:
        return None
    fim=min(filme.fade,total/2)
    fontes=[f'[a{i}]' for i in range(len(filtros))]
    if filme.ducking and musica and voz:
        # O compressor recebe o áudio real da fala, incluindo pausas e atraso.
        # Completar a chave com silêncio mantém a trilha depois da última frase.
        filtros.append(f'{voz}apad=whole_len={amostras},atrim=end_sample={amostras},asetpts=N/SR/TB,asplit=2[fala][chave]')
        filtros.append(f'{musica}[chave]sidechaincompress=threshold=0.022:ratio=5:attack=15:'
                       'release=380:knee=4:detection=rms[trilha]')
        fontes[fontes.index(voz)]='[fala]'
        fontes[fontes.index(musica)]='[trilha]'
    mistura=''.join(fontes)+f'amix=inputs={len(fontes)}:duration=longest:normalize=0'
    if filme.normalizar:
        mistura+=',loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000'
    mistura+=f',alimiter=limit=0.94:level=0:latency=1,apad=whole_len={amostras},atrim=end_sample={amostras},asetpts=N/SR/TB'
    if fim:
        mistura+=f',afade=t=in:d={fim},afade=t=out:st={total-fim}:d={fim}'
    filtros.append(mistura+'[som]')
    graph=folder/'audio.txt'
    graph.write_text(';'.join(filtros),encoding='ascii')
    out=folder/'mix.wav'
    cmd.extend(['-filter_complex_script',str(graph),'-map','[som]','-c:a','pcm_s16le','-ar','48000','-ac','2','-t',f'{total:.9f}','-fs',str(limite),str(out)])
    if os.name=='nt' and len(subprocess.list2cmdline(cmd))>32000:
        raise ValueError('Excesso de caminhos no áudio, divida o filme em partes.')
    with (folder/'som.log').open('wb') as log:
        proc=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stderr=log,stdout=subprocess.DEVNULL,creationflags=FLAGS)
        result=engine._wait(proc,cancel,max(90,total*2))
    if result:
        raise ValueError('Falha na mistura de áudio. '+(folder/'som.log').read_text('utf8','replace')[-450:])
    with wave.open(str(out),'rb') as mix:
        if mix.getnframes()!=amostras or out.stat().st_size>limite:
            raise ValueError('A mistura de áudio não corresponde ao relógio do filme.')
    return out


PERFIS=fala.PERFIS


def _modelos():
    from desktop import speech
    return speech.piper_voices()


def _sapi(acao):
    import pythoncom
    from win32com.client.dynamic import Dispatch
    def executar():
        locutor=Dispatch('SAPI.SpVoice')
        lista=locutor.GetVoices()
        return acao(locutor,[lista.Item(i) for i in range(lista.Count)])
    pythoncom.CoInitialize()
    try:
        return executar()
    finally:
        pythoncom.CoUninitialize()


def vozes():
    nomes=list(_modelos())
    if os.name=='nt':
        try:
            nomes.extend(_sapi(lambda _,itens:[v.GetDescription() for v in itens]))
        except (ImportError,OSError):
            pass
    return nomes


def _frases(texto,ritmo,perfil):
    for t in fala.planejar(texto,ritmo,None,perfil)[1]:
        yield t.texto,t.ritmo,t.pausa


def _modular(amostras,fator,ganho):
    """Pequeno deslocamento de altura compensado na duração pedida ao Piper."""
    if (fator==1 and ganho==1) or not amostras:
        return amostras
    pcm=np.frombuffer(amostras,dtype='<i2')
    if fator!=1:
        pcm=np.interp(np.arange(0,len(pcm),fator),np.arange(len(pcm)),pcm)
    pico=max(1.,float(np.max(pcm)),-float(np.min(pcm)))
    return np.rint(pcm*min(ganho,32760/pico)).astype('<i2').tobytes()


def _piper(destino,modelo,frases):
    from piper_tts import PiperVoice, SynthesisConfig
    synth=PiperVoice.load(modelo)
    hz=synth.config.sample_rate
    parametros=inspect.signature(SynthesisConfig).parameters
    with wave.open(str(destino),'wb') as saida:
        saida.setnchannels(1)
        saida.setsampwidth(2)
        saida.setframerate(hz)
        for i,t in enumerate(frases):
            fator=2**(t.altura/12)
            config=dict(length_scale=fator/(1+.085*t.ritmo))
            if 'noise_scale' in parametros and t.perfil!='natural':
                config['noise_scale']=t.variacao
            opcoes=SynthesisConfig(**config)
            inicio=saida.getnframes()
            for bloco in synth.synthesize(t.texto,syn_config=opcoes):
                saida.writeframes(_modular(bloco.audio_int16_bytes,fator,t.ganho))
                if saida.getnframes()>1800*hz:
                    raise ValueError('A narração excede 30 minutos.')
            if inicio==saida.getnframes() and any(x.isalnum() for x in t.texto):
                raise ValueError(f'A voz não produziu áudio no trecho {i+1}.')
            t.intervalo=(inicio/hz,saida.getnframes()/hz)
            if i+1<len(frases):
                saida.writeframes(bytes(2*round(hz*t.pausa/1000)))


def _xml_sapi(frases):
    partes=[]
    for i,t in enumerate(frases):
        nivel=min(100,round(96*t.ganho))
        altura=round(t.altura)
        partes.append(f'<rate absspeed="{t.ritmo}"><pitch absmiddle="{altura}">'
                      f'<volume level="{nivel}">{escape(t.texto)}</volume></pitch></rate>')
        if i+1<len(frases) and t.pausa:
            partes.append(f'<silence msec="{t.pausa}"/>')
    return '<volume level="100">'+''.join(partes)+'</volume>'


def _windows(locutor,itens,nome,frases,saida):
    from win32com.client.dynamic import Dispatch
    if nome:
        voz=next((v for v in itens if v.GetDescription().casefold()==nome),None)
        if voz is None:
            voz=next((v for v in itens if nome in v.GetDescription().casefold()),None)
    else:
        voz=next((v for v in itens if any(a.lstrip('0')=='416'
                  for a in v.GetAttribute('Language').split(';'))),None)
    if voz is None:
        raise ValueError('Escolha uma voz instalada. '+', '.join(v.GetDescription() for v in itens))
    locutor.Voice=voz
    stream=Dispatch('SAPI.SpFileStream')
    stream.Open(str(saida),3,False)
    try:
        locutor.AudioOutputStream=stream
        if len(frases)==1 and frases[0].perfil=='natural':
            locutor.Rate=frases[0].ritmo
            locutor.Speak(frases[0].texto,16)  # SPF_IS_NOT_XML
        else:
            locutor.Speak(_xml_sapi(frases),8)  # SPF_IS_XML. Só marcas geradas pelo aplicativo.
    finally:
        stream.Close()
    return voz.GetDescription()


def _escolher(voz,nomes):
    busca=(voz or '').strip().casefold()
    if busca in ('feminina','feminino','voz feminina'):
        busca='helena'
    for nome,arquivo in nomes.items():
        if busca in (nome.casefold(),arquivo.stem.casefold(),arquivo.name.casefold(),
                     arquivo.stem.casefold()+' (piper)'):
            return nome
    return next((v for v in nomes if busca in v.casefold()),None)


def _copiar_wav(arq,destino):
    with wave.open(str(arq),'rb') as origem:
        if (origem.getframerate(),origem.getnchannels(),origem.getsampwidth())!=(48000,1,2):
            raise ValueError('Formato de voz inválido. Esperado PCM mono a 48 kHz.')
        if destino.getnframes()+origem.getnframes()>1800*48000:
            raise ValueError('A narração excede 30 minutos.')
        while dados:=origem.readframes(65536):
            destino.writeframes(dados)


def narrar(texto,ritmo,voz,interpretacao='natural',pronuncias=None):
    from filme import exigir_sintese
    exigir_sintese()
    if not texto.strip() or not -5<=ritmo<=5 or len(texto)>12000:
        raise ValueError('Texto vazio, muito longo ou ritmo fora do intervalo de -5 a 5.')
    inicial,trechos=fala.planejar(texto,ritmo,voz,interpretacao,pronuncias)
    from desktop import speech
    nomes=_modelos()
    rel=dict(perfil=interpretacao,vozes=[],trechos=[],pausa_inicial_ms=inicial,
             pausas_ms=inicial+sum(t.pausa for t in trechos))
    with tempfile.TemporaryDirectory(prefix='travessia-locucao-') as tmp:
        raiz=pathlib.Path(tmp)
        bruto=raiz/'bruta.wav'
        convertido=raiz/'convertida.wav'
        f=raiz/'voz.wav'
        with wave.open(str(f),'wb') as destino:
            destino.setparams((1,2,48000,0,'NONE',''))
            destino.writeframes(bytes(96*inicial))
            for pedido,grupo in groupby(trechos,key=lambda t:t.voz):
                partes=list(grupo)
                opcao=_escolher(pedido,nomes)
                if opcao:
                    motor='Piper'
                    _piper(bruto,nomes[opcao],partes)
                elif os.name=='nt':
                    motor='SAPI'
                    busca=(pedido or '').strip().casefold()
                    opcao=_sapi(lambda loc,itens:_windows(loc,itens,busca,partes,bruto))
                else:
                    raise ValueError('Voz indisponível. Escolha uma voz Piper instalada ou importe um WAV.')
                if opcao not in rel['vozes']:
                    rel['vozes'].append(opcao)
                speech.convert(bruto,convertido,48000,raiz,lambda:False)
                base=destino.getnframes()/48000
                _copiar_wav(convertido,destino)
                for t in partes:
                    dados=dict(voz=opcao,motor=motor,perfil=t.perfil,ritmo=t.ritmo,pausa_ms=t.pausa,
                               altura=round(t.altura,2) if motor=='Piper' else round(t.altura))
                    if t.intervalo:
                        dados.update(inicio=round(base+t.intervalo[0],4),fim=round(base+t.intervalo[1],4))
                    rel['trechos'].append(dados)
                destino.writeframes(bytes(96*partes[-1].pausa))
                convertido.unlink()
                bruto.unlink()
        dur=speech.projects.duration(f)
        if not .05<dur<=1800:
            raise ValueError('Narração vazia ou maior que 30 minutos.')
        nome=publicar(f,pasta('gerados')/('voz-'+uid()+'.wav'))
        return dict(arquivo=nome,duracao=round(dur,3),voz=rel['vozes'][0],
                    interpretacao=interpretacao,relatorio_interpretacao=rel)
