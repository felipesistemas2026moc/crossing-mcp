"""Single-shot, synchronous CPU renderer. No downloads, project saves, speech or music."""
from math import cos, isfinite, radians, sin, sqrt
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import cv2 as cv
import imageio_ffmpeg
import numpy as np


TIPOS = ('supernova', 'buraco_negro', 'orbita', 'estrela', 'duelo', 'voo_luz')
RATE = 48000


def _base(w, h, tipo):
    # More resolution for ink contours. Preserve portrait/square geometry.
    area = 768*432 if tipo == 'duelo' else 640*360
    factor = min(1., sqrt(area/(w*h)))
    return max(2,round(w*factor/2)*2), max(2,round(h*factor/2)*2)


def _espaco(tipo, w, h, n, fps, seed, orbital=False):
    from astrofisica import Universo
    from roteiro2d import Plano
    # Align the collapse or the transmitter with an actual exposure.
    flash = max(1,round(n*(.24 if tipo=='supernova' else .16)))
    fraction = min(.8,flash/n)
    speed = {'voo_luz':1.,'orbita':1.,'supernova':.88,'estrela':.75,'buraco_negro':1.13}[tipo]
    plano = Plano(tipo=tipo,duracao=n/fps,evento=fraction,velocidade=speed,semente=seed)
    # Compose the ejection/orbit on the long axis. A horizontal frame simply
    # cropped into portrait would lose both the satellite and the shock front.
    W,H = max(w,h),min(w,h)
    universe = Universo(plano,W,H)
    universe.camera_orbital=orbital
    angle = {'voo_luz':0.,'supernova':-.8,'estrela':3.,'buraco_negro':-6.,'orbita':-3.5}[tipo]
    # Keep all four corners inside the source throughout the roll. Reflecting
    # the margins produces a second, backwards-moving signal near the edges.
    limit = radians(abs(angle)+1.7)
    scale = cos(limit)+(W/H)*sin(limit)+4/H
    def frame(i):
        u = i/max(1,n-1)
        # An exact event instant avoids jumping past a very narrow flash.
        t = plano.duracao*fraction if i==flash else i/fps
        rgb = universe.quadro(t)
        # One steady bank. The motion of gas, fragments and orbits is internal.
        bank = angle + (u-.5)*3.4
        transform = cv.getRotationMatrix2D(((W-1)*.5,(H-1)*.5),bank,scale)
        rgb = cv.warpAffine(rgb,transform,(W,H),flags=cv.INTER_CUBIC)
        return cv.rotate(rgb,cv.ROTATE_90_CLOCKWISE) if h>w else rgb
    cues = [flash] if tipo in ('supernova','orbita') else []
    return frame,cues


def _duelo(w, h, n, fps, seed):
    import filme as f
    from duelo import Duelo, CONTATOS
    from fotografia import CINEMA
    # In portrait, keep a moving fighter in frame as the opponent retreats.
    shots=[]
    if h>w:
        for shot in CINEMA:
            update={}
            if shot.alvo=='geral':
                update['y']=max(-.4,shot.y-.12)
                update['escala']=min(.95,shot.escala)
            if shot.segundo>=8.44:
                update.update(alvo='vesper',corte=shot.segundo==8.44,x=.13,escala=1.)
            shots.append(shot.model_copy(update=update))
    camera=f.DirecaoAcao(estilo='cinema',tomadas=shots,arrasto=.55,tremor=.54,linhas=.5,
                         velocidade_fundo=.52,hitstop=3,aberracao=.08)
    c=f.Cena(fonte='@duelo',duracao=9,elenco=('hana','vesper'),direcao_acao=camera,
             intensidade=1.,semente=seed)
    c.arquivo()
    palco=Duelo(w,h,c)
    # Retiming is monotonic. Align every contact with its own source frame.
    # A short insert gets the first clash rather than a sped-up nine-second loop.
    if n/fps<3:
        t0=max(.0,CONTATOS[0]-.55*n/fps)
        t1=min(CONTATOS[1]-.15,CONTATOS[0]+.45*n/fps)
    else:
        t0,t1=0.,9.
    contacts=[q for q in CONTATOS if t0<q<t1]
    indices=[min(n-1,max(1,round((q-t0)*n/(t1-t0)))) for q in contacts]
    timeline=np.interp(np.arange(n),[0,*indices,n],[t0,*contacts,t1])
    def frame(i):
        return palco.quadro(float(timeline[i]),n/(t1-t0))
    return frame,indices


def _som(tipo,n,fps,seed,cues,cancel,*,inicio=0,fim=None):
    """Foley and synthesized air pressure, with event onsets on the video clock."""
    from paisagem_sonora3d import sintetizar
    if fim is None:
        fim=n
    data=dict(fps=fps,quadros=[()] * n,eventos=[])
    effects=[]
    for j,q in enumerate(cues):
        t=q/fps
        if tipo=='duelo':
            data['eventos'].append(dict(segundo=t,ator=j%2,contato=True))
            effects.append(dict(segundo=t,ator=1-j%2,som='metal',intensidade=.64))
        elif tipo=='supernova':
            effects.append(dict(segundo=t,ator=0,som='trovao',intensidade=1.25))
        elif tipo=='orbita':
            effects.append(dict(segundo=t,ator=1,som='voo',intensidade=.31))
    # Keep the scene's complete event list, RNG order, echoes and envelope.
    # sintetizar truncates only after mixing, so a tail can span several cuts.
    if cues:
        pcm=sintetizar(data,effects,0,seed,False,inicio,fim,cancel)
    else:
        # Stars and black holes use only the seeded bed below. No need to
        # allocate a two-minute stereo field of silence for a small excerpt.
        pcm=np.zeros(((fim-inicio)*(RATE//fps),2),dtype='<i2')
    rng=np.random.default_rng(seed+127)
    # Generate the broadband bed in small blocks with continuous control points.
    size=len(pcm)
    length=n/fps
    offset=inicio*(RATE//fps)
    for ch in range(2):
        sources=[]
        for rate,gain in ((114,.044),(405,.013),(6140,.0025)):
            sources.append((rate,gain,rng.standard_normal(int(length*rate)+4,dtype=np.float32)))
        for start in range(0,size,RATE):
            if cancel():
                raise InterruptedError('Render cancelado.')
            stop=min(start+RATE,size)
            t=np.arange(offset+start,offset+stop,dtype=np.float64)/RATE
            air=np.zeros(len(t),np.float32)
            for rate,gain,seq in sources:
                u=t*rate
                k=u.astype(int)
                air+=gain*(seq[k]+(u-k)*(seq[k+1]-seq[k]))
            level=.39+.09*np.sin(1.4*t+.53*ch)
            if tipo=='supernova':
                d=t-cues[0]/fps
                level+=np.where(d<0,.35*np.exp(np.minimum(d,0)*2),1.25*np.exp(-np.maximum(0,d)*.93))
            elif tipo=='buraco_negro':
                level+=.28+.12*np.sin(3.6*t+ch*1.7)
            elif tipo=='orbita':
                level*=.5
            fade=np.clip(np.minimum(t,length-t)/min(.2,length/4),0.,1.)
            values=(pcm[start:stop,ch]/32768.+air*level)*fade
            pcm[start:stop,ch]=np.rint(np.tanh(values)*30500).astype('<i2')
    return pcm


def _encode(path, wav, frame, n, fps, base, size, update, check):
    w,h=base
    W,H=size
    cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-nostdin','-hide_banner','-loglevel','error',
         '-xerror','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-framerate',str(fps),
         '-i','pipe:0','-protocol_whitelist','file','-f','wav','-i',str(wav),
         '-map','0:v:0','-map','1:a:0','-filter_threads','2',
         '-vf',f'scale={W}:{H}:flags=lanczos:out_color_matrix=bt709,setsar=1',
         '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
         '-c:v','libx264','-threads','3','-preset','veryfast','-crf','15','-pix_fmt','yuv420p',
         '-c:a','aac','-b:a','160k','-movflags','+faststart','-f','mp4',str(path)]
    with tempfile.TemporaryFile(dir=path.parent) as err:
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=err,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            for i in range(n):
                check()
                rgb=frame(i)
                if rgb.dtype!=np.uint8 or rgb.shape!=(h,w,3):
                    raise RuntimeError('CENA_QUADRO: o motor entregou um quadro inválido.')
                p.stdin.write(np.ascontiguousarray(rgb).data)
                if i%max(1,fps//4)==0 or i==n-1:
                    update(.08+.88*(i+1)/n,f'Quadro {i+1} de {n}')
            p.stdin.close()
            check()
            if p.wait(timeout=90)!=0:
                raise RuntimeError('CENA_FFMPEG: falha ao finalizar H.264 e AAC.')
        except BrokenPipeError as exc:
            raise RuntimeError('CENA_FFMPEG: o codificador interrompeu o vídeo.') from exc
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
            if not p.stdin.closed:
                try:
                    p.stdin.close()
                except BrokenPipeError:
                    pass


def _janela(fps,duracao,inicio,total,quantidade):
    """Return the scene length and a half-open interval on its native frame clock."""
    if type(inicio) is not int or inicio<0:
        raise ValueError('CENA_JANELA: início deve ser um quadro inteiro a partir de zero.')
    if type(duracao) not in (int,float) or not 0<duracao<=30 or not isfinite(duracao):
        raise ValueError('CENA_TEMPO: duração inválida ou superior a 30 segundos.')
    if total is None:
        if inicio or quantidade is not None:
            raise ValueError('CENA_JANELA: informe o total de quadros da cena inteira.')
        if duracao<.1:
            raise ValueError('CENA_TEMPO: escolha de 0,1 a 30 segundos.')
        n=max(3,round(duracao*fps))
        return n,0,n
    limite=(30 if fps==30 else 120)*fps
    if type(total) is not int or not 3<=total<=limite:
        raise ValueError(f'CENA_JANELA: use entre 3 e {limite} quadros na cena inteira.')
    if quantidade is None:
        quantidade=round(duracao*fps)
    if type(quantidade) is not int or not 1<=quantidade<=30*fps or inicio+quantidade>total:
        raise ValueError('CENA_JANELA: trecho vazio ou fora dos limites da cena.')
    # The two cut points may be rounded separately on a different edit clock.
    if abs(quantidade-duracao*fps)>1.+1e-8:
        raise ValueError('CENA_JANELA: duração incompatível com os quadros do trecho.')
    return total,inicio,inicio+quantidade


def renderizar(tipo:str, destino:Path, duracao:float, largura:int, altura:int, seed:int,
               *, progresso=None, cancelar=None, inicio_quadro=0, total_quadros=None,
               quadros_trecho=None, orbital=False)->dict:
    """Render one scene or an interval of it on the original time axis.

    duracao describes the requested excerpt. When total_quadros is present it
    fixes the animation, audio and event timeline across all independent jobs.
    inicio_quadro is zero-based. Event indices in the result are clip-local.
    """
    if tipo not in TIPOS:
        raise ValueError('CENA_INDISPONIVEL: tipo sem motor autônomo.')
    fps=30 if tipo=='duelo' else 24
    total,inicio,fim=_janela(fps,duracao,inicio_quadro,total_quadros,quadros_trecho)
    n=fim-inicio
    if any(type(v) is not int or v%2 or not 128<=v<=4096 for v in (largura,altura)):
        raise ValueError('CENA_TELA: use dimensões pares entre 128 e 4096.')
    if type(seed) is not int or not 0<=seed<=2147483647:
        raise ValueError('CENA_SEMENTE: use um inteiro de 0 a 2147483647.')
    destino=Path(destino)
    if destino.suffix.lower()!='.mp4' or destino.exists() or destino.is_symlink():
        raise ValueError('CENA_DESTINO: informe um novo arquivo MP4.')
    w,h=_base(largura,altura,tipo)
    cancel=cancelar or (lambda:False)
    update=progresso or (lambda fraction,stage:None)
    def check():
        if cancel():
            raise InterruptedError('Render cancelado.')
    check()
    update(0.,'Montando a cena')
    if tipo=='duelo':
        cena,cues=_duelo(w,h,total,fps,seed)
    else:
        cena,cues=_espaco(tipo,w,h,total,fps,seed,**({'orbital':True} if orbital else {}))
    # Both engines compute past motion and particle trails analytically from
    # this frame's time. No warm-up render or shared mutable state is required.
    def frame(i):
        return cena(inicio+i)
    check()
    update(.05,'Sincronizando ambiente e efeitos')
    with tempfile.TemporaryDirectory(prefix='crossing-tomada-') as temp:
        wav=Path(temp)/'ambiente.wav'
        out=Path(temp)/'pronto.mp4'
        with wave.open(str(wav),'wb') as sound:
            sound.setparams((2,2,RATE,0,'NONE','not compressed'))
            sound.writeframes(_som(tipo,total,fps,seed,cues,cancel,inicio=inicio,fim=fim).tobytes())
        _encode(out,wav,frame,n,fps,(w,h),(largura,altura),update,check)
        check()
        update(.98,'Verificando MP4')
        with out.open('rb') as src:
            if out.stat().st_size<256 or src.read(8)[4:]!=b'ftyp':
                raise RuntimeError('CENA_FFMPEG: MP4 incompleto.')
        check()
        destino.parent.mkdir(parents=True,exist_ok=True)
        with destino.open('xb') as dst:
            try:
                with out.open('rb') as src:
                    shutil.copyfileobj(src,dst,1024*1024)
            except BaseException:
                dst.close()
                destino.unlink(missing_ok=True)
                raise
    update(1.,'Cena pronta')
    return dict(tipo=tipo,caminho=str(destino),fps=fps,quadros=n,duracao=n/fps,
                inicio_quadro=inicio,total_quadros=total,quadros_trecho=n,
                amostras_audio=n*(RATE//fps),
                largura=largura,altura=altura,base=[w,h],seed=seed,audio='AAC 48 kHz estéreo, efeitos originais',
                eventos_quadros=[q-inicio for q in cues if inicio<=q<fim],
                motor='Duelo Eclipse' if tipo=='duelo' else 'Universo',
                elenco=['Hana','Vesper'] if tipo=='duelo' else [])
