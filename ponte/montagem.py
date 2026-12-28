"""Uma linha do tempo para vídeo, fotografias e cenas 3D."""
from bisect import bisect_right
from functools import lru_cache
import io
import hashlib
import math
from pathlib import Path
import tempfile

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageColor

from desktop import engine, engine_text as texto, engine_fx as fx
from filme import HOME, pasta, uid, recurso
from midia import audio, Clipe, sondar
import cosmos
import cinema
import distribuir as grupo
import cache_cenas
import labial
import paisagem
import movimento


@lru_cache(maxsize=4)
def titulo(w,h,titulo,detalhe,cor,pos):
    largura=int(w*(.86 if pos=='centro' or h>w else .57))
    tam=int(min(w,h)*(.103 if w>h else .118))
    font,linhas=texto.fit(titulo,tam,largura,3,True)
    sub,faixas=texto.fit(detalhe,round(tam*.275),largura,2,False)
    dy=round(font.size*1.24)
    bloco=Image.new('RGBA',(largura+10,dy*len(linhas)+round(sub.size*(1.55*len(faixas)+1.9))+16))
    d=ImageDraw.Draw(bloco)
    anchor={'esquerda':'lt','centro':'mt','direita':'rt'}[pos]
    x={'esquerda':4,'centro':bloco.width//2,'direita':bloco.width-4}[pos]
    y=3
    for l in faixas:
        d.text((x,y),' '.join(l),font=sub,fill=cor,anchor=anchor,stroke_width=1,stroke_fill=(0,0,0,75))
        y+=round(sub.size*1.55)
    if faixas:
        y+=round(sub.size*.48)
    for l in linhas:
        d.text((x,y),' '.join(l),font=font,fill='#F7F6EF',anchor=anchor,
               stroke_width=max(1,round(font.size*.012)),stroke_fill=(0,0,0,66))
        y+=dy
    return bloco


def rotular(pixels,c,u,cor):
    if not (c.titulo or c.detalhe or c.legenda):
        return pixels
    pic=Image.fromarray(pixels)
    w,h=pic.size
    k=fx.smooth(min(u*7+.08,(1-u)*7))
    if c.titulo or c.detalhe:
        img=titulo(w,h,c.titulo,c.detalhe,cor,c.posicao)
        x={'esquerda':int(.066*w),'direita':int(.934*w)-img.width,'centro':(w-img.width)//2}[c.posicao]
        y=int((h-img.height)*(.45 if c.legenda else .52)+(1-k)*.026*h)
        alpha=img.getchannel('A').point(lambda v:round(v*k))
        pic.paste(img,(x,y),alpha)
    if c.legenda:
        painel=texto.footer(w,h,c.legenda,-1,ImageColor.getrgb(cor),'','')
        texto.paste_frame(pic,painel,h-painel.height,k)
    return np.asarray(pic)


def unir(a,b,modo,v):
    v=fx.smooth(v)
    if modo in ('panorama','desfocar'):
        if v<=0:return a.copy()
        if v>=1:return b.copy()
        h,w=a.shape[:2]
        pulso=4*v*(1-v)
        if modo=='panorama':
            # Panorama horizontal contínuo. O obturador acompanha a velocidade,
            # com duas tomadas contíguas em vez de misturar dois rostos.
            raio=min(w//4,round(.055*w*pulso))
            inicio=v*w
            margem=raio+2
            i=math.floor(inicio)
            esquerda=cv.copyMakeBorder(a[:,max(0,i-margem):],0,0,max(0,margem-i),0,cv.BORDER_REPLICATE)
            direita=cv.copyMakeBorder(b[:,:min(w,i+margem)],0,0,0,max(0,i+margem-w),cv.BORDER_REPLICATE)
            faixa=np.concatenate([esquerda,direita],axis=1)
            if raio:faixa=cv.blur(faixa,(raio*2+1,1))
            return cv.addWeighted(faixa[:,margem:margem+w],1-(inicio-i),
                                  faixa[:,margem+1:margem+w+1],inicio-i,0)
        # Mudança de foco com um pico de desfoque na troca dos planos.
        peso=fx.smooth(max(0,min(1,(v-.22)/.56)))
        quadro=cv.addWeighted(a,1-peso,b,peso,0)
        sigma=min(h,w)*.023*pulso**2
        if sigma<.25:return quadro
        fator=max(1,round(sigma/3))
        if fator>1:quadro=cv.resize(quadro,(max(1,w//fator),max(1,h//fator)),interpolation=cv.INTER_AREA)
        quadro=cv.GaussianBlur(quadro,(0,0),sigma/fator)
        return cv.resize(quadro,(w,h),interpolation=cv.INTER_LINEAR) if fator>1 else quadro
    if modo=='cortina':
        h,w=a.shape[:2]
        peso=np.clip((v*1.16-.015-np.arange(w,dtype=np.float32)/w)/.14,0,1)
        return fx.mix(a,b,np.tile(peso,(h,1)))
    if modo=='preto':
        return cv.addWeighted(a,max(0,1-2*v),b,max(0,2*v-1),0)
    brilho=116*math.sin(math.pi*v)**4 if modo=='luz' else 0.
    return cv.addWeighted(a,1-v,b,v,brilho)


class Pista:
    def __init__(self,filme,amostra=False):
        self.filme=filme
        self.fps=filme.fps
        self.inicios,self.n,self.tr=filme.tempos()
        self.frames=self.inicios[-1]+self.n[-1]
        self.duration=self.frames/self.fps
        self.w,self.h=filme.dimensoes(amostra)
        self.amostra=amostra
        self.partilha=None
        self.cache=None
        self.cancel=lambda:False
        self.palavras=[]
        self.fala=None
        self.trajetorias={}
        self.style={}
        self.quality='rapida' if amostra or filme.resolucao=='rascunho' else 'alta'
        self.optical=False
        self.notes,self.methods=set(),set()
        self.fontes={}
        self.info={}
        self.ganhos={}
        self.referencia=cinema.referencia(recurso(filme.referencia_cor)) if filme.referencia_cor else None
        if self.referencia is not None:
            self.methods.add('Continuidade por referência de cor')
        if filme.look!='original':
            self.methods.add('Cor de filme · '+filme.look)
        self.overlay=None
        if filme.legendas:
            from desktop import projects
            arquivo=recurso(filme.legendas,('.srt',))
            palavras=projects._srt(arquivo)
            for palavra in palavras:
                palavra['inicio']+=filme.inicio_voz
                palavra['fim']+=filme.inicio_voz
            self.palavras=palavras
            self.overlay=texto.Overlay(dict(palavras=palavras,estilo=dict(karaoke=True,frases=True,cor=filme.cor)))
        for i,c in enumerate(filme.cenas):
            path=c.video()
            if path:
                meta=sondar(path)
                if c.inicio+self.n[i]/self.fps*c.velocidade>meta['duracao']+.065:
                    raise ValueError(f'Cena {i+1} ultrapassa os {meta["duracao"]:.3f} s da fonte.')
                self.info[i]=meta
                if min(meta['largura'],meta['altura'])<min(self.w,self.h):
                    self.notes.add(f'Cena {i+1} ampliada a partir de {meta["largura"]}×{meta["altura"]}.')
        self.fade=min(filme.fade*self.fps,self.frames*.5)

    def __enter__(self):
        return self

    def __exit__(self,*args):
        for leitor in self.fontes.values():
            if isinstance(leitor,Clipe):
                leitor.fechar()
        self.fontes.clear()

    def imagem(self,i,n):
        c=self.filme.cenas[i]
        w,h=self.w,self.h
        u=(n+.5)/self.n[i]
        if self.cache:
            pixels=self.cache.ler(i,n)
            if pixels is not None:
                self.methods.add('Cena reutilizada sem perda')
                return rotular(pixels,c,u,self.filme.cor)
        casar=self.referencia is not None and i not in self.ganhos
        relevo=None
        if i in self.info:
            if c.estabilizar and i not in self.trajetorias:
                self.trajetorias[i]=movimento.trajetoria(c,w,h,self.fps,self.n[i],self.cancel)
                if self.trajetorias[i] is None:
                    self.notes.add(f'Cena {i+1} mantida sem estabilização por falta de trajetória segura.')
                else:
                    self.methods.add('Estabilização de trajetória por fluxo óptico')
            if i not in self.fontes:
                # Após uma falha de leitura, decodificar desde o início para
                # preservar a mesma cadência do original, mesmo em câmera lenta.
                primeiro=0 if self.cache and n else n
                leitor=Clipe(c,w,h,self.fps,self.n[i],primeiro,self.amostra)
                self.fontes[i]=leitor
                for anterior in range(primeiro,n):
                    if self.cache.cancel():
                        raise InterruptedError('Exportação cancelada.')
                    leitor.ler(anterior)
            pixels=self.fontes[i].ler(n)
            if c.estabilizar:
                pixels=movimento.aplicar(pixels,self.trajetorias[i],n)
            self.methods.add('Clipe de vídeo')
            if casar:
                # Usar sempre o mesmo ponto da tomada, inclusive ao buscar
                # uma prévia avulsa numa posição arbitrária.
                meio=self.n[i]//2
                leitor=Clipe(c,128,72,self.fps,self.n[i],meio,True)
                try:
                    ref=cinema.media(leitor.ler(meio))
                finally:
                    leitor.fechar()
        elif c.fonte=='@plano':
            from planos2d import Palco
            if i not in self.fontes:self.fontes[i]=Palco(c.plano,w,h)
            pixels=self.fontes[i].quadro(c.inicio+n*c.velocidade/self.fps)
            self.methods.add('Plano dirigido · '+c.plano.tipo)
            if casar:ref=cinema.media(self.fontes[i].quadro(c.inicio))
        elif c.fonte=='@tracos':
            from tracos import Tela
            if i not in self.fontes:self.fontes[i]=Tela(c.tracos,w,h)
            tela=self.fontes[i]
            pixels=tela.quadro(c.inicio+n*c.velocidade/self.fps)
            self.methods.add('Traços 2D · desenho vetorial em camadas')
            if casar:ref=cinema.media(tela.quadro(c.inicio))
        elif c.fonte=='@desenho':
            from pranchas import Palco
            if i not in self.fontes:self.fontes[i]=Palco(w,h,c)
            palco=self.fontes[i]
            pixels=palco.quadro(c.inicio+n*c.velocidade/self.fps,u)
            self.methods.add('Desenho · '+palco.metodo)
            self.notes.update(palco.avisos)
            if casar:ref=cinema.media(palco.quadro(c.inicio,0.))
        elif c.fonte=='@gesto':
            from palco_gesto import Palco
            if i not in self.fontes:self.fontes[i]=Palco(w,h,c)
            tela=self.fontes[i]
            pixels=tela.quadro(c.inicio+n*c.velocidade/self.fps)
            self.methods.add('Coreografia 2D · articulações, câmera e efeitos ancorados')
            if casar:ref=cinema.media(tela.quadro(c.inicio))
        elif c.fonte=='@mocap':
            from coreografia import Movimento
            if i not in self.fontes:self.fontes[i]=Movimento(w,h,c)
            pixels=self.fontes[i].quadro(c.inicio+n*c.velocidade/self.fps)
            self.methods.add('COCO18 · poses e articulações dirigidas')
            if casar:ref=cinema.media(self.fontes[i].quadro(c.inicio))
        elif c.fonte=='@duelo':
            from duelo import Duelo
            if i not in self.fontes:self.fontes[i]=Duelo(w,h,c)
            pixels=self.fontes[i].quadro(c.inicio+n*c.velocidade/self.fps,self.fps/c.velocidade)
            self.methods.add('Duelo · dois atores, contatos, arena em perspectiva e partículas')
            if casar:ref=cinema.media(self.fontes[i].quadro(c.inicio))
        elif c.fonte=='@acao':
            from acao import Sequencia,relogio
            if i not in self.fontes:self.fontes[i]=Sequencia(w,h,c.semente)
            t=c.inicio+n*c.velocidade/self.fps
            pixels=self.fontes[i].quadro(relogio(t,c.batidas_acao),c.intensidade,self.fps/c.velocidade)
            if c.inverter_acao:pixels=cv.flip(pixels,1)
            self.methods.add('Ação · cinemática inversa, trajetória em arcos e panorâmica')
            if casar:ref=cinema.media(self.fontes[i].quadro(c.inicio,c.intensidade,self.fps/c.velocidade))
        elif c.fonte=='@vale':
            pixels=paisagem.quadro(c,n/self.fps,w,h)
            self.methods.add('Vale 3D · terreno, sombras e reflexos do lago')
            if casar:
                ref=cinema.media(paisagem.quadro(c,c.duracao*.5,160,90))
        elif c.fonte=='@anime':
            import animacao
            if self.fala is None:self.fala=labial.Fala(self.filme,self.palavras,self.cancel)
            if self.fala.dialogo is not None:self.methods.add('Dublagem por personagem')
            if i not in self.fontes:self.fontes[i]=animacao.Composicao(c,w,h)
            instante=(self.inicios[i]+n+.5)/self.fps
            pixels=self.fontes[i].quadro(c.inicio+n/self.fps*c.velocidade,u,self.fala.boca(instante))
            self.methods.add('Anime · poses, camadas e câmera')
            if casar:ref=cinema.media(pixels)
        elif c.fonte=='@apresentador':
            if self.fala is None:
                self.fala=labial.Fala(self.filme,self.palavras,self.cancel)
                if self.fala.dialogo is not None:self.methods.add('Dublagem por personagem')
                elif len(self.fala.energia):
                    self.methods.add('Boca articulada pela voz')
                    if self.fala.eventos:
                        self.methods.add('Visemas aproximados do SRT em português')
                else:
                    self.notes.add('Apresentador sem narração audível. A boca permanece em repouso.')
            t=(self.inicios[i]+n+.5)/self.fps
            pixels=labial.quadro(c,t,u,w,h,self.fala.boca(t))
            self.methods.add('Lume · ilustração animada')
            if casar:
                ref=cinema.media(labial.quadro(c,0,.5,160,90,labial.Boca()))
        elif not c.arquivo():
            pixels=(self.partilha.quadro(i,c,n,w,h,self.fps) if self.partilha else
                    cosmos.quadro(c,n/self.fps,w,h))
            self.methods.add('3D procedural')
            if casar:
                ref=cinema.media(cosmos.quadro(c,c.duracao*.5,160,90))
        else:
            if i not in self.fontes:
                path=c.arquivo()
                cena=cinema.foto(c)
                legado=c.movimento=='manual' and not c.foco and not any(c.deslocamento)
                if legado:
                    # Manter o enquadramento dos projetos antigos do Studio.
                    cena['camera']=c.camera
                cfg=dict(imagens=[path.name],cenas=[cena],saida=dict(fps=self.fps,qualidade=self.quality))
                self.fontes[i]=engine.Timeline(cfg,path.parent,w,h)
                if not legado:
                    self.fontes[i].fields=cinema.Trajetoria(c)
                    self.methods.add('Câmera · '+c.movimento)
                    if cena.get('foco'):
                        self.methods.add('Foco dinâmico')
                    if any(c.deslocamento):
                        self.methods.add('Movimento independente')
            foto=self.fontes[i]
            pixels=foto.scene(0,n/self.fps)
            if c.acabamento:
                relevo=cinema.relevo(foto,n/self.fps)
            self.methods.update(foto.methods)
            self.notes.update(foto.notes)
            if casar:
                ref=cinema.media(foto.asset(0).rgb)
        if casar:
            self.ganhos[i]=cinema.ganho(self.referencia,ref)
        if c.efeitos_acao and (not c.direcao_acao or c.direcao_acao.passe in ('final','efeitos')):
            from planos2d import efeitos_tela
            pixels=efeitos_tela(pixels,c.efeitos_acao,n/self.fps,c.semente)
        if c.acabamento:
            pixels=cinema.acabamento(pixels,c.luz,relevo)
            self.methods.add('Exposição e contraste local')
            if relevo is not None:
                self.methods.add('Sombras por profundidade')
        if c.luz!='natural' and c.fonte!='@vale':
            pixels=cinema.iluminar(pixels,c.luz,u)
            self.methods.add('Dispersão de luz · '+c.luz)
        pixels=cinema.finalizar(pixels,self.filme.look,self.ganhos.get(i,(1.,1.,1.)),c.tom)
        if self.cache:
            self.cache.gravar(i,n,pixels)
        if (self.amostra or n==self.n[i]-1) and i in self.fontes:
            obj=self.fontes.pop(i)
            if isinstance(obj,Clipe):
                obj.fechar()
        return rotular(pixels,c,u,self.filme.cor)

    def frame(self,t):
        q=max(0,min(round(t*self.fps),self.frames-1))
        i=bisect_right(self.inicios,q)-1
        n=q-self.inicios[i]
        pixels=self.imagem(i,n)
        if i and n<self.tr[i-1]:
            anterior=self.imagem(i-1,q-self.inicios[i-1])
            pixels=unir(anterior,pixels,self.filme.cenas[i-1].transicao,(n+.5)/self.tr[i-1])
        if self.overlay:
            pixels=np.asarray(self.overlay.draw(Image.fromarray(pixels),{},i,n/self.fps,t,1.))
        if self.fade:
            luz=fx.smooth(min(q+.5,self.frames-.5-q)/self.fade)
            if luz<1:
                pixels=cv.convertScaleAbs(pixels,alpha=luz)
        return pixels,(None,i,n,t,1.)

    @staticmethod
    def compose(frame,caption):
        return frame


def previa(filme,segundo=None):
    with Pista(filme,True) as pista:
        if segundo is None:
            instantes=[(n+(count+tr-pista.tr[i])//2)/pista.fps
                       for i,(n,count,tr) in enumerate(zip(pista.inicios,pista.n,[0]+pista.tr[:-1]))]
            if len(instantes)>8:
                instantes=[instantes[i] for i in np.linspace(0,len(instantes)-1,8,dtype=int)]
        elif 0<=segundo<pista.duration:
            instantes=[segundo]
        else:
            raise ValueError('Instante fora do filme.')
        w,h=pista.w,pista.h
        cols=min(len(instantes), 2 if w>h else 4)
        saida=Image.new('RGB',(cols*(w+4)-4,math.ceil(len(instantes)/cols)*(h+4)-4),'#101114')
        for j,t in enumerate(instantes):
            saida.paste(Image.fromarray(pista.frame(t)[0]),((j%cols)*(w+4),(j//cols)*(h+4)))
        buf=io.BytesIO()
        saida.save(buf,format='JPEG',quality=91)
        return buf.getvalue()


def verificar_previa(filme,cancel=lambda:False):
    """Inspect a draft on the real timeline. Optical changes are review cues, not verdicts."""
    import pranchas
    continuidade=pranchas.continuidade(filme)
    avisos=[]
    if continuidade['avisos']:
        avisos.append('Confira trocas de aparência, escala ou cadência em continuidade.')
    selo=hashlib.sha256(filme.model_dump_json().encode())
    amostras=[]
    with Pista(filme,True) as pista:
        pista.cancel=cancel
        for i,(inicio,n,tr) in enumerate(zip(pista.inicios,pista.n,pista.tr)):
            if cancel():raise InterruptedError()
            entrada=pista.tr[i-1] if i else 0
            meio=inicio+(entrada+n-tr)//2
            # Add two interior samples for each moving take, excluding overlaps.
            indices={meio}
            if filme.cenas[i].fonte.startswith('@') or i in pista.info:
                indices.update(inicio+entrada+round((n-entrada-tr-1)*q) for q in (.2,.8))
            cena=filme.cenas[i]
            if cena.plano:
                a=cena.plano
                tempos=[e.inicio+.35*(e.fim-e.inicio) for e in a.efeitos]
                if a.tipo=='supernova':tempos.extend([.02*a.duracao,a.evento*a.duracao,.95*a.duracao])
                tempos.extend(p.segundo+c.atraso for c in a.camadas for p in c.poses)
                for t in tempos[:20]:
                    local=round((t-cena.inicio)*pista.fps/cena.velocidade)
                    if entrada<=local<n-tr:indices.add(inicio+local)
            if cena.gesto:
                for evento in cena.gesto.partitura.eventos:
                    local=round((evento.t-cena.inicio)*pista.fps/cena.velocidade)
                    if entrada<=local<n-tr:indices.add(inicio+local)
            if cena.personagens and cena.fonte=='@duelo':
                from duelo import CONTATOS
                for t in (.2,1.06,*(cena.golpes_duelo or CONTATOS),6.15):
                    local=round((t-cena.inicio)*pista.fps/cena.velocidade)
                    if entrada<=local<n-tr:indices.add(inicio+local)
            anterior=None
            for q in sorted(indices):
                if cancel():raise InterruptedError()
                pixels,_=pista.frame(q/pista.fps)
                if pixels.shape!=(pista.h,pista.w,3) or pixels.dtype!=np.uint8:
                    raise ValueError(f'Prévia inválida na cena {i+1}, quadro {q}.')
                mini=cv.resize(pixels,(96,54),interpolation=cv.INTER_AREA)
                selo.update(mini.tobytes())
                y=cv.cvtColor(mini,cv.COLOR_RGB2GRAY)
                luz=float(y.mean())
                if luz<5 or luz>250:avisos.append(f'Cena {i+1} quase uniforme em preto ou branco.')
                if anterior is not None and abs(luz-anterior)>85:
                    avisos.append(f'Cena {i+1} com salto de luz perto de {q/pista.fps:.2f} s. Confira o efeito.')
                anterior=luz
                amostras.append(dict(cena=i+1,quadro=int(q),luma=round(luz,1)))
        avisos.extend(sorted(pista.notes))
    return dict(assinatura=selo.hexdigest(),amostras=amostras,avisos=list(dict.fromkeys(avisos)),
                continuidade=continuidade['avisos'],atores=continuidade['atores'],
                escopo='Amostras de rascunho e atributos declarados. Confira rostos e intenção dos cortes na prévia.')


def render(filme,progress,cancel,distribuir=False,reutilizar=True,previa_aprovada=None):
    progress(.002,'Verificando prévia e continuidade das cenas')
    controle=verificar_previa(filme,cancel)
    if previa_aprovada is not None and controle['assinatura']!=previa_aprovada:
        raise ValueError('Prévia alterada. Confira a versão atual com revisar e previa antes de exportar.')
    with Pista(filme) as pista, tempfile.TemporaryDirectory(prefix='travessia-mix-') as tmp:
        progress(.005,'Preparando áudio e fontes')
        wav=audio(filme,Path(tmp),pista.info,cancel)
        arq=pasta('exportados')/('travessia-'+uid()+'.mp4')
        with grupo.Equipe(distribuir,cancel) as equipe, cache_cenas.Cache(pista,reutilizar,cancel) as cache:
            pista.cancel=cancel
            pista.partilha=equipe
            pista.cache=cache
            report=engine.render_timeline(pista,wav,arq,progress,cancel)
        report['controle_visual']=controle
        report['avisos']=list(dict.fromkeys(list(report.get('avisos',[]))+controle['avisos']))
        report['distribuicao']=equipe.relatorio
        report['cache']=cache.relatorio
        report.pop('interpolacao',None)
        report['fonte']=arq.relative_to(HOME).as_posix()
        return report
