"""Original stereo outdoor ambience and synchronized physical effects. No speech or score."""
import math
from pathlib import Path
import subprocess
import wave
import numpy as np

RATE=48000


def sintetizar(data,cues,vento,semente,floresta,inicio,fim,cancel):
    r=RATE
    fps=data['fps']
    size=round(len(data['quadros'])*r/fps)
    wavefield=np.zeros((size,2),np.float32)
    random=np.random.default_rng(semente)
    def ruido(n,rate):
        m=max(2,round(n*rate/r))
        return np.interp(np.arange(n),np.linspace(0,n-1,m),random.normal(size=m)).astype('f')
    def colocar(t,s,pan=0):
        i=round(t*r)
        n=min(len(s),size-i)
        if i<0 or n<=0:return
        vol=(min(1,max(-1,pan))+1)*math.pi/4
        wavefield[i:i+n,0]+=s[:n]*math.cos(vol)
        wavefield[i:i+n,1]+=s[:n]*math.sin(vol)
    def efeito(t,pan,tipo,ganho):
        x=np.arange(int(.79*r),dtype='f')/r
        env=np.minimum(1,x*710)
        if tipo in ('cristal','metal'):
            v=sum(np.sin((j+1)*x*6.283*f)*np.exp(-x*j*6)/j for j,f in enumerate([815,1331,2210,2843],1))
        elif tipo in ('vento','eco','chama','voo'):
            v=(ruido(len(x),620)+.28*ruido(len(x),8800))*np.exp(-((x-.115)/.085)**2)
        else:
            v=.65*np.sin(6.283*(46*x+4.5*(1-np.exp(-x*31))))*np.exp(-x*12)
            v+=ruido(len(x),4200)*np.exp(-x*43)*.38+ruido(len(x),194)*np.exp(-x*13)
            if tipo=='trovao':v+=ruido(len(x),1100)*np.exp(-x*6)*np.sin(143*x)
        colocar(t,v*env*ganho,pan)
    if floresta:
        for c in range(2):
            if cancel():raise InterruptedError()
            gust=np.clip(.72+.28*ruido(size,.75),.1,1.45)
            wavefield[:,c]=(ruido(size,270)*.022+ruido(size,6100)*.007)*gust*(vento**.5)
            wavefield[:,c]+=ruido(size,11500)*.004
        # Scattered calls pause after a collision. Birds take off in a staggered burst.
        hits=[e['segundo'] for e in data['eventos'] if e.get('contato')]
        for t in np.arange(.06,size/r,1.68):
            if any(0<t-a<.85 for a in hits):continue
            pan=random.uniform(-1,1)
            hz=random.uniform(2100,3600)
            for k in range(3):
                x=np.arange(5400,dtype='f')/r
                phase=6.283*(hz*x+random.uniform(-3900,5100)*x*x+.22*np.sin(117*x))
                colocar(t+k*.145,np.sin(phase)*np.sin(x*np.pi/.1125)**2*.026,pan)
        for t in hits:
            for j in range(3):efeito(t+.12+j*.12,j*.4-.6,'voo',.021)
    for e in data['eventos']:
        t=e['segundo']
        pan=1 if e['ator'] else -1
        efeito(max(0,t-.20),.4*pan,'vento',.062)
        if e.get('contato'):efeito(t,.25*pan,'impacto',.47)
    for e in cues:
        efeito(e['segundo'],.47 if e['ator'] else -.47,e['som'],.29*e['intensidade'])
    old={}
    for n,row in enumerate(data['quadros']):
        for i,p in enumerate(row):
            for joint in ['ankle_r','ankle_l']:
                key=i,joint
                y=p[joint][1]
                if old.get(key,0)>.135>=y:
                    efeito(n/fps,.38 if i else -.38,'passo',.097)
                old[key]=y
    for c,delay in enumerate([.061,.083]):
        k=int(delay*r)
        wavefield[k:,c]+=.16*wavefield[:-k,1-c]
    fade=min(size//2,int(r*.04))
    wavefield[:fade]*=np.linspace(0,1,fade)[:,None]
    wavefield[-fade:]*=np.linspace(1,0,fade)[:,None]
    return (np.tanh(wavefield[round(inicio*r/fps):round(fim*r/fps)]*1.3)*30200).astype('<i2')


def montar(output,op,data,cues,inicio,fim,cancel):
    import midia,bloqueio
    audio=sintetizar(data,cues,op['vento'],op.get('semente',42),op['ambiente']=='floresta',inicio,fim,cancel)
    from uuid import uuid4
    dst=Path(output).with_name('mix-'+uuid4().hex+'.mp4')
    wav=dst.with_suffix('.wav')
    with wave.open(str(wav),'wb') as file:
        file.setparams((2,2,RATE,0,'NONE','not compressed'))
        file.writeframes(audio.tobytes())
    cmd=midia.BASE+[*midia.entrada(output),*midia.entrada(wav),'-map','0:v:0','-map','1:a:0','-c:v','copy',
                    '-c:a','aac','-b:a','192k','-movflags','+faststart',str(dst)]
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                          creationflags=midia.FLAGS) as proc:
        try:
            if bloqueio._aguardar(proc,cancel,180):raise ValueError('Erro ao sincronizar o som da cena.')
        finally:
            if proc.poll() is None:proc.kill()
    if not midia.sondar(dst)['audio']:raise ValueError('Faixa de áudio ausente.')
    return dst
