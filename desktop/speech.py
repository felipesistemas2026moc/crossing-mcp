"""Narração e transcrição locais. O áudio nunca sai do computador."""
import json, math, os, re, subprocess, tempfile, wave, uuid, shutil, time
from pathlib import Path
import imageio_ffmpeg
if __package__:
    from . import projects
else:
    import projects

HOME=Path(__file__).resolve().parent.parent
MODELS=Path(os.environ.get("TRAVESSIA_MODELS") or HOME/"modelos")
VOICE="Faber • Português do Brasil (neural)"
PIPER=MODELS/"pt_BR-faber-medium.onnx"
WHISPER=MODELS/"whisper"/"whisper-cli.exe"
MODEL=MODELS/"ggml-base.bin"
SAPI=Path(os.environ.get("TRAVESSIA_SAPI") or HOME/"Voz.exe")
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def voz_cliente():
    return os.getenv('TRAVESSIA_VOZ')=='cliente' or (HOME.name=='app' and (HOME.parent/'.voz-cliente').is_file())

def piper_voices():
    if voz_cliente():return {}
    names={}
    for path in sorted(MODELS.glob('*.onnx')):
        if not re.fullmatch(r'[a-z]{2,3}_[A-Z]{2}-[\w.-]+',path.stem):
            continue
        if not path.is_file() or not path.with_suffix('.onnx.json').is_file():
            continue
        labels={'pt_BR-helena-medium':'Helena • Português do Brasil (feminina)',
                'pt_BR-cadu-medium':'Cadu • Português do Brasil (neural)'}
        name=VOICE if path==PIPER else labels.get(path.stem,path.stem+' (Piper)')
        names[name]=path
    return {VOICE:PIPER,**names} if VOICE in names else names

def voices():
    if voz_cliente():return []
    names=list(piper_voices())
    if SAPI.is_file():
        try:
            data=subprocess.check_output([SAPI],timeout=8,creationflags=FLAGS,stderr=subprocess.DEVNULL).decode('utf-8-sig')
            names += [s.strip() for s in data.splitlines() if s.strip()]
        except (OSError,subprocess.SubprocessError):
            pass
    return names

def run(cmd, cancel, folder, update=None,timeout=1800):
    # Redirecionar progresso para arquivo evita bloquear o produtor em pipes cheios.
    trace=Path(folder)/"process.log"
    start=time.monotonic()
    with trace.open('wb') as log:
        p=subprocess.Popen(cmd,cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                           stderr=log,creationflags=FLAGS)
        try:
            while p.poll() is None:
                if cancel(): raise InterruptedError()
                if time.monotonic()-start>timeout: raise ValueError("Tempo de processamento do áudio excedido.")
                if update:
                    with trace.open('rb') as reader:
                        reader.seek(max(0,trace.stat().st_size-2048))
                        states=re.findall(rb'progress\s*=\s*(\d+)%',reader.read())
                        if states: update(min(1,int(states[-1])/100))
                time.sleep(.15)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    if p.returncode:
        detail=trace.read_text('utf-8',errors='replace').strip().splitlines()
        raise ValueError("Falha ao processar o áudio. "+(detail[-1][:250] if detail else "Confira o formato e a instalação."))

def convert(src,dst,hz,folder,cancel):
    run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-nostdin','-i',src,
         '-map','0:a:0','-ac','1','-ar',str(hz),'-c:a','pcm_s16le',dst],cancel,folder)

def narrate(config,root,options,progress,cancel):
    if voz_cliente():raise ValueError('A síntese local está desativada. Importe a voz do cliente.')
    text=str(options.get('text','')).strip()
    if not 1<=len(text)<=15000: raise ValueError("A narração deve ter de 1 a 15.000 caracteres.")
    names=voices()
    if not names: raise ValueError("Nenhuma voz local disponível. Confira os modelos Piper deste computador.")
    voice=options.get('voice') or names[0]
    if voice not in names: raise ValueError("Escolha uma voz disponível.")
    rate=max(-5,min(5,int(options.get('rate',0))))
    progress(.05,'Preparando a narração local')
    with tempfile.TemporaryDirectory(prefix='travessia-voz-') as d:
        folder=Path(d)
        wav=folder/'bruta.wav'
        modelos=piper_voices()
        if voice in modelos:
            from piper_tts import PiperVoice, SynthesisConfig
            synth=PiperVoice.load(modelos[voice])
            opts=SynthesisConfig(length_scale=1/(1+.085*rate))
            parts=[s.strip() for s in re.split(r'(?<=[.!?…])\s+|\n+',text) if s.strip()]
            chunks=[]
            for part in parts:
                while len(part)>420:
                    end=part.rfind(" ",0,420)
                    if end<100:end=420
                    chunks.append(part[:end]);part=part[end:].strip()
                chunks.append(part)
            with wave.open(str(wav),'wb') as out:
                out.setnchannels(1);out.setsampwidth(2);out.setframerate(synth.config.sample_rate)
                for i,part in enumerate(chunks):
                    if cancel():raise InterruptedError()
                    progress(.12+.74*i/len(chunks),f'Narrando trecho {i+1} de {len(chunks)}')
                    for chunk in synth.synthesize(part,syn_config=opts):
                        out.writeframes(chunk.audio_int16_bytes)
                    if i<len(chunks)-1: out.writeframes(bytes(2*int(.16*synth.config.sample_rate)))
        else:
            (folder/'fala.txt').write_text(text,'utf-8')
            run([SAPI,voice,str(rate),folder/'fala.txt',wav],cancel,folder)
        progress(.9,'Preparando o áudio a 48 kHz')
        dst=folder/'voz.wav'
        convert(wav,dst,48000,folder,cancel)
        if cancel(): raise InterruptedError()
        sec=projects.duration(dst)
        if not .05<sec<=1800: raise ValueError('Narração vazia ou maior que 30 minutos.')
        name='assets/voz-'+uuid.uuid4().hex[:16]+'.wav'
        (root/'assets').mkdir(exist_ok=True)
        shutil.copyfile(dst,root/name)
        config.update(audio=name,palavras=[])
        config['estilo']['karaoke']=False
        return config, f'{voice} • {sec:.1f} s. Para sincronizar as palavras, use Transcrever áudio.'

def read_words(raw,limit):
    # O modo "split on word" do whisper.cpp inclui offsets em milissegundos.
    words=[]
    for seg in raw.get("transcription",[]):
        tokens=seg.get("text","").strip().split()
        if not tokens:continue
        a,b=(min(limit,max(0,float(seg['offsets'][k])/1000)) for k in ('from','to'))
        a=max(a,words[-1]['fim'] if words else 0)
        if b<=a:b=min(limit,a+.035*len(tokens))
        weights=[max(1,len(s)) for s in tokens];total=sum(weights)
        for token,w in zip(tokens,weights):
            end=a+(b-a)*w/total
            if re.fullmatch(r'[.,!?…:;]+',token) and words:
                words[-1]['texto']+=token
                words[-1]['fim']=max(words[-1]['fim'],round(end,3))
            elif end-a>=.001 and not token.startswith('[_'):
                words.append({'texto':token,'inicio':round(a,3),'fim':round(end,3)})
            a=end; total-=w
    if not words:raise ValueError('Nenhuma fala detectada. Confira o áudio e o idioma.')
    if len(words)>12000:raise ValueError('Divida a narração em trechos com até 12.000 palavras.')
    return words

def srt(words):
    def at(t):
        sec,ms=divmod(round(t*1000),1000);m,s=divmod(sec,60);h,m=divmod(m,60)
        return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'
    return ''.join(f"{i+1}\n{at(w['inicio'])} --> {at(w['fim'])}\n{w['texto']}\n\n" for i,w in enumerate(words))

def has_whisper():
    import importlib.util
    return MODEL.is_file() and (WHISPER.is_file() or importlib.util.find_spec('pywhispercpp') is not None)

def transcribe(config,root,progress,cancel,idioma='pt'):
    if idioma not in ('pt','en'): raise ValueError('Idioma de transcrição inválido.')
    if not has_whisper(): raise ValueError("Modelo de transcrição local ausente.")
    src=projects.media(root,config.get('audio',''))
    with tempfile.TemporaryDirectory(prefix='travessia-fala-') as d:
        folder=Path(d)
        wav=folder/'voz.wav'
        progress(.04,'Convertendo para fala mono')
        convert(src,wav,16000,folder,cancel)
        limit=projects.duration(wav)
        progress(.10,'Reconhecendo fala em '+('português' if idioma=='pt' else 'inglês'))
        if WHISPER.is_file():
            run([WHISPER,'-m',MODEL,'-f',wav,'-of',folder/'fala','-l',idioma,'-oj','-ml','1','-sow','-pp','-ng',
                 '-t',str(min(6,os.cpu_count() or 2))],cancel,folder,
                lambda p:progress(.1+.85*p,'Sincronizando as palavras'),max(600,limit*6+60))
            raw=json.loads((folder/'fala.json').read_text('utf-8'))
        else:
            import numpy as np
            from pywhispercpp.model import Model
            with wave.open(str(wav),'rb') as pcm:
                data=np.frombuffer(pcm.readframes(pcm.getnframes()),dtype='<i2').astype(np.float32)/32768
            model=Model(str(MODEL), language=idioma, translate=False, n_threads=3, print_progress=False,
                        print_realtime=False, token_timestamps=True,max_len=1,split_on_word=True)
            trechos=model.transcribe(data,abort_callback=cancel)
            if cancel():raise InterruptedError()
            raw=dict(transcription=[dict(text=s.text,offsets={'from':s.t0*10,'to':s.t1*10}) for s in trechos])
        config['palavras']=read_words(raw,limit)
        config['estilo'].update(legendas=True,karaoke=True)
        return config, f"{len(config['palavras'])} palavras detectadas. Revise nomes, valores e tempos antes da publicação."
